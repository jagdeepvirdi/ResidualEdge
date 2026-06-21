"""
Priority 11 — Foundation Model Gate Test.

Walk-forward comparison of 5 Strategy E variants across all deployed pairs.
Gate: V4 (all FM signals combined) OOS Sharpe must exceed V0 (baseline) for
Foundation Model overlays to be enabled.

Variants:
  V0  Baseline  — z-score signal only (Strategy E as-is)
  V1  +TimesFM  — spread direction vote gates entry (skip opposing entries)
  V2  +Kronos   — vol-regime filter scales position size (1.0× or 0.5×)
  V3  +Chronos  — uncertainty band scales position size (1.0×, 0.75×, or 0.5×)
  V4  Combined  — V1 gate + V2 regime scale + V3 uncertainty scale

Walk-forward parameters:
  CONTEXT_DAYS = 126   history window before each test fold (initialises z-score)
  TEST_DAYS    = 42    out-of-sample test window per fold (~2 months)
  STEP_DAYS    = 21    step between folds (~1 month overlap)

Output:
  research/fm_gate_results.csv   — per-pair, per-variant results + aggregate
  stdout                         — PASS / FAIL determination

Usage:
  cd backend
  python -m strategy_e.fm_backtest_gate
  python -m strategy_e.fm_backtest_gate --pairs JINDALSTEL_TATASTEEL,IRCON_IRFC
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from datetime import date
from pathlib import Path
from typing import NamedTuple

import numpy as np

# FM wrappers (each gracefully falls back to a proxy if real package not installed)
from strategy_e.forecast_timesfm import (
    predict_direction as tfm_direction,
    is_using_real_model as tfm_real,
)
from strategy_e.forecast_chronos2 import (
    predict_size_multiplier as chronos_size,
    is_using_real_model as chronos_real,
)
from strategy_e.forecast_kronos import (
    predict_vol_regime as kronos_regime,
    is_using_real_model as kronos_real,
)
from strategy_e.cointegration import (
    PairConfig,
    load_pairs_from_config,
    _load_price_series,
)


def _load_prices_with_yf_fallback(
    symbol_a: str, symbol_b: str, lookback_days: int
) -> tuple[np.ndarray, np.ndarray]:
    """
    Load aligned close prices — tries DB first, falls back to Yahoo Finance (.NS suffix).
    Fallback is silent if yfinance / curl_cffi is unavailable.
    """
    close_a, close_b = _load_price_series(symbol_a, symbol_b, lookback_days)
    if close_a.size > 0 and close_b.size > 0:
        return close_a, close_b

    # DB empty or unreachable — try yfinance
    log.info(
        "DB returned no data for %s/%s — trying Yahoo Finance …", symbol_a, symbol_b
    )
    try:
        import yfinance as yf  # type: ignore
        from datetime import date, timedelta

        try:
            from yf_session import get_session

            sess = get_session()
        except Exception:
            sess = None

        end = date.today()
        start = end - timedelta(days=lookback_days + 60)
        tickers = [f"{symbol_a}.NS", f"{symbol_b}.NS"]
        kw = {
            "start": str(start),
            "end": str(end),
            "auto_adjust": True,
            "progress": False,
        }
        if sess is not None:
            kw["session"] = sess

        df = yf.download(tickers, **kw)["Close"]
        df = df.dropna()
        if df.empty or df.shape[1] < 2:
            log.warning(
                "Yahoo Finance returned no usable data for %s/%s", symbol_a, symbol_b
            )
            return np.array([]), np.array([])

        col_a = f"{symbol_a}.NS"
        col_b = f"{symbol_b}.NS"
        if col_a not in df.columns or col_b not in df.columns:
            log.warning(
                "Yahoo Finance columns missing for %s/%s — got %s",
                symbol_a,
                symbol_b,
                list(df.columns),
            )
            return np.array([]), np.array([])

        log.info(
            "Yahoo Finance: %d aligned bars for %s/%s", len(df), symbol_a, symbol_b
        )
        return df[col_a].to_numpy(dtype=float), df[col_b].to_numpy(dtype=float)

    except Exception as exc:
        log.warning(
            "Yahoo Finance fallback failed for %s/%s: %s", symbol_a, symbol_b, exc
        )
        return np.array([]), np.array([])


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ── Walk-forward parameters ────────────────────────────────────────────────────
CONTEXT_DAYS = 126  # pre-test window for z-score warm-up
TEST_DAYS = 42  # test window per fold
STEP_DAYS = 21  # step between fold starts
MIN_FOLDS = 2  # skip pair if fewer folds available
LOOKBACK_DAYS = 800  # total calendar days of price history to request

# ── Signal parameters (mirroring PairConfig defaults) ─────────────────────────
Z_WINDOW = 60  # rolling z-score window

# ── Cost model (simplified round-trip) ────────────────────────────────────────
ROUND_TRIP_COST_FRAC = (
    0.0020  # 20bps per round trip (NSE CNC: STT+exchange+GST+slippage)
)

# ── Gate threshold ─────────────────────────────────────────────────────────────
GATE_MARGIN = 0.0  # V4 must exceed V0 by at least this Sharpe (0 = strictly better)


class FoldResult(NamedTuple):
    pair_id: str
    fold: int
    n_days: int
    v0_sharpe: float
    v1_sharpe: float
    v2_sharpe: float
    v3_sharpe: float
    v4_sharpe: float
    v0_n_trades: int
    v4_n_trades: int


# ── Rolling z-score (no-look-ahead, expanding context window) ─────────────────


def _rolling_z(spread: np.ndarray, window: int = Z_WINDOW) -> np.ndarray:
    """
    Compute rolling z-score for each bar using only prior `window` bars.
    No look-ahead: z[i] uses spread[max(0, i-window):i].
    """
    z = np.zeros(len(spread))
    for i in range(1, len(spread)):
        seg = spread[max(0, i - window) : i]
        mu, sigma = seg.mean(), seg.std()
        z[i] = (spread[i] - mu) / sigma if sigma > 1e-9 else 0.0
    return z


# ── Core simulation: one test fold, one variant ───────────────────────────────


def _simulate(
    context_spread: np.ndarray,
    test_spread: np.ndarray,
    test_prices_a: np.ndarray,
    test_prices_b: np.ndarray,
    hedge_ratio: float,
    entry_z: float,
    exit_z: float,
    stop_z: float,
    use_direction_gate: bool = False,
    use_vol_regime: bool = False,
    use_uncertainty: bool = False,
) -> tuple[np.ndarray, int]:
    """
    Simulate z-score mean-reversion strategy on test_spread.

    context_spread is prepended to allow rolling z-score to be well-initialised
    at the start of the test period.

    Returns:
        daily_pnl  — array of daily P&L fractions (length = len(test_spread) - 1)
        n_trades   — number of round trips completed
    """
    full_spread = np.concatenate([context_spread, test_spread])
    n_ctx = len(context_spread)

    # Pre-compute rolling z-score across the full combined window
    z_full = _rolling_z(full_spread, window=Z_WINDOW)

    # Slice to the test period only
    z_test = z_full[n_ctx:]
    sp_test = full_spread[n_ctx:]

    # Pre-compute FM signals for each day of the test period.
    # Each FM call sees the expanding context: context + test[0:d].
    # We cache them as arrays to avoid per-bar branching in the hot loop.
    n_test = len(sp_test)
    direction_gate = np.ones(n_test, dtype=float)  # +1 allow, -1 skip
    vol_mult = np.ones(n_test, dtype=float)
    unc_mult = np.ones(n_test, dtype=float)

    if use_direction_gate or use_vol_regime or use_uncertainty:
        for d in range(n_test):
            history = full_spread[: n_ctx + d + 1]  # expanding window
            # Use test-period prices up to day d for vol-regime (proxy EWMA uses last 20-60 days)
            price_a = test_prices_a[: d + 1]
            price_b = test_prices_b[: d + 1]

            if use_direction_gate:
                direction_gate[d] = tfm_direction(history, float(z_test[d]))

            if use_vol_regime:
                vol_mult[d] = kronos_regime(price_a, price_b, hedge_ratio)

            if use_uncertainty:
                unc_mult[d] = chronos_size(history)

    # ── Simulate trading ───────────────────────────────────────────────────────
    raw_signal = 0  # integer: -1, 0, +1 (z-score decision)
    daily_pnl = []
    n_trades = 0

    for i in range(1, n_test):
        z_prev = float(z_test[i - 1])

        # ── Entry / exit decision based on z-score ─────────────────────────
        prev_signal = raw_signal

        if raw_signal == 0:
            if z_prev < -entry_z:
                new_signal = 1  # LONG spread (expect revert up)
            elif z_prev > entry_z:
                new_signal = -1  # SHORT spread (expect revert down)
            else:
                new_signal = 0

            if new_signal != 0 and use_direction_gate:
                # direction_gate[i]: +1 = confirms, 0 = neutral, -1 = opposes
                if direction_gate[i] < 0:
                    new_signal = 0  # FM opposes entry → skip
            raw_signal = new_signal
        else:
            if abs(z_prev) < exit_z or abs(z_prev) > stop_z:
                raw_signal = 0  # EXIT

        # Count completed round trips
        if prev_signal != 0 and raw_signal == 0:
            n_trades += 1

        # Effective position = raw_signal × FM size multipliers
        eff = float(raw_signal) * vol_mult[i] * unc_mult[i]

        # ── Daily P&L fraction on spread ───────────────────────────────────
        sp_prev = float(sp_test[i - 1])
        sp_now = float(sp_test[i])
        denom = abs(sp_prev) + 1e-9
        ret = (sp_now - sp_prev) / denom

        pnl = eff * ret

        # Apply round-trip cost when position flips (entry or exit)
        if (prev_signal != 0) != (raw_signal != 0):
            pnl -= ROUND_TRIP_COST_FRAC

        daily_pnl.append(pnl)

    return np.array(daily_pnl, dtype=float), n_trades


def _sharpe(pnl: np.ndarray) -> float:
    if len(pnl) < 5:
        return 0.0
    std = pnl.std()
    return float(pnl.mean() / std * np.sqrt(252)) if std > 1e-10 else 0.0


# ── Walk-forward evaluation for a single pair ─────────────────────────────────


def _evaluate_pair(pair: PairConfig) -> list[FoldResult]:
    """
    Load price history and run walk-forward folds for all 5 variants.

    Returns one FoldResult per fold, or [] if insufficient data.
    """
    close_a, close_b = _load_prices_with_yf_fallback(
        pair.symbol_a, pair.symbol_b, LOOKBACK_DAYS
    )
    n = min(len(close_a), len(close_b))

    min_required = CONTEXT_DAYS + MIN_FOLDS * TEST_DAYS
    if n < min_required:
        log.warning(
            "Pair %s: only %d price bars (need %d) — skipping",
            pair.pair_id,
            n,
            min_required,
        )
        return []

    close_a = close_a[-n:]
    close_b = close_b[-n:]
    spread = close_a - pair.hedge_ratio * close_b

    results: list[FoldResult] = []
    fold_start = 0

    while True:
        ctx_end = fold_start + CONTEXT_DAYS
        test_end = ctx_end + TEST_DAYS
        if test_end > n:
            break

        ctx_spread = spread[fold_start:ctx_end]
        test_spread = spread[ctx_end:test_end]
        test_a = close_a[ctx_end:test_end]
        test_b = close_b[ctx_end:test_end]

        # Run all 5 variants
        common_kw = dict(
            context_spread=ctx_spread,
            test_spread=test_spread,
            test_prices_a=test_a,
            test_prices_b=test_b,
            hedge_ratio=pair.hedge_ratio,
            entry_z=pair.entry_z,
            exit_z=pair.exit_z,
            stop_z=pair.stop_z,
        )
        pnl_v0, t0 = _simulate(**common_kw)
        pnl_v1, t1 = _simulate(use_direction_gate=True, **common_kw)
        pnl_v2, t2 = _simulate(use_vol_regime=True, **common_kw)
        pnl_v3, t3 = _simulate(use_uncertainty=True, **common_kw)
        pnl_v4, t4 = _simulate(
            use_direction_gate=True,
            use_vol_regime=True,
            use_uncertainty=True,
            **common_kw,
        )

        fold_idx = len(results)
        results.append(
            FoldResult(
                pair_id=pair.pair_id,
                fold=fold_idx,
                n_days=len(pnl_v0),
                v0_sharpe=_sharpe(pnl_v0),
                v1_sharpe=_sharpe(pnl_v1),
                v2_sharpe=_sharpe(pnl_v2),
                v3_sharpe=_sharpe(pnl_v3),
                v4_sharpe=_sharpe(pnl_v4),
                v0_n_trades=t0,
                v4_n_trades=t4,
            )
        )

        fold_start += STEP_DAYS

    log.info(
        "Pair %-30s  %d folds  V0 avg=%.3f  V4 avg=%.3f",
        pair.pair_id,
        len(results),
        np.mean([r.v0_sharpe for r in results]) if results else 0.0,
        np.mean([r.v4_sharpe for r in results]) if results else 0.0,
    )
    return results


# ── Aggregate results across all pairs and folds ──────────────────────────────


def _aggregate(all_folds: list[FoldResult]) -> dict[str, float]:
    """Weight-average across all folds by n_days."""
    if not all_folds:
        return {k: 0.0 for k in ("v0", "v1", "v2", "v3", "v4")}
    weights = np.array([r.n_days for r in all_folds], dtype=float)
    total = weights.sum()
    if total < 1:
        weights = np.ones(len(all_folds))
        total = float(len(all_folds))
    return {
        "v0": float(np.dot(weights, [r.v0_sharpe for r in all_folds]) / total),
        "v1": float(np.dot(weights, [r.v1_sharpe for r in all_folds]) / total),
        "v2": float(np.dot(weights, [r.v2_sharpe for r in all_folds]) / total),
        "v3": float(np.dot(weights, [r.v3_sharpe for r in all_folds]) / total),
        "v4": float(np.dot(weights, [r.v4_sharpe for r in all_folds]) / total),
    }


# ── Write CSV ─────────────────────────────────────────────────────────────────


def _write_csv(
    all_folds: list[FoldResult],
    aggregate: dict[str, float],
    gate_passed: bool,
    output_path: Path,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        # Header block
        writer.writerow(["RESIDUAL EDGE — Foundation Model Gate Test"])
        writer.writerow(["run_date", date.today().isoformat()])
        writer.writerow(["gate_result", "PASS" if gate_passed else "FAIL"])
        writer.writerow(["v0_agg_sharpe", f"{aggregate['v0']:.4f}"])
        writer.writerow(["v4_agg_sharpe", f"{aggregate['v4']:.4f}"])
        writer.writerow(["gate_margin", f"{aggregate['v4'] - aggregate['v0']:.4f}"])
        writer.writerow(
            [
                "v1_backend",
                "timesfm (real)" if tfm_real() else "AR(5) proxy",
            ]
        )
        writer.writerow(
            [
                "v2_backend",
                "kronos (real)" if kronos_real() else "EWMA proxy",
            ]
        )
        writer.writerow(
            [
                "v3_backend",
                "chronos (real)" if chronos_real() else "bootstrap proxy",
            ]
        )
        writer.writerow([])

        # Per-fold results
        writer.writerow(
            [
                "pair_id",
                "fold",
                "n_days",
                "v0_sharpe",
                "v1_sharpe",
                "v2_sharpe",
                "v3_sharpe",
                "v4_sharpe",
                "v0_trades",
                "v4_trades",
            ]
        )
        for r in all_folds:
            writer.writerow(
                [
                    r.pair_id,
                    r.fold,
                    r.n_days,
                    f"{r.v0_sharpe:.4f}",
                    f"{r.v1_sharpe:.4f}",
                    f"{r.v2_sharpe:.4f}",
                    f"{r.v3_sharpe:.4f}",
                    f"{r.v4_sharpe:.4f}",
                    r.v0_n_trades,
                    r.v4_n_trades,
                ]
            )

        # Aggregate row
        writer.writerow([])
        writer.writerow(
            [
                "AGGREGATE",
                "all",
                "",
                f"{aggregate['v0']:.4f}",
                f"{aggregate['v1']:.4f}",
                f"{aggregate['v2']:.4f}",
                f"{aggregate['v3']:.4f}",
                f"{aggregate['v4']:.4f}",
                "",
                "",
            ]
        )

    log.info("Results written to %s", output_path)


# ── CLI entry point ───────────────────────────────────────────────────────────


def run_gate(pair_filter: list[str] | None = None) -> bool:
    """
    Run the full gate test.

    Args:
        pair_filter: if provided, only evaluate pairs whose pair_id is in this list.

    Returns:
        True if gate passes (V4 Sharpe > V0 Sharpe + GATE_MARGIN), False otherwise.
    """
    log.info("=" * 70)
    log.info("Foundation Model Gate Test — Priority 11")
    log.info("  V1 TimesFM:   %s", "real model" if tfm_real() else "AR(5) proxy")
    log.info("  V2 Kronos:    %s", "real model" if kronos_real() else "EWMA proxy")
    log.info(
        "  V3 Chronos-2: %s", "real model" if chronos_real() else "bootstrap proxy"
    )
    log.info("  CONTEXT=%dd  TEST=%dd  STEP=%dd", CONTEXT_DAYS, TEST_DAYS, STEP_DAYS)
    log.info("=" * 70)

    pairs = load_pairs_from_config()
    if not pairs:
        log.error("No pairs loaded from strategy_e_pairs.json — aborting.")
        return False

    if pair_filter:
        pairs = [p for p in pairs if p.pair_id in pair_filter]
        if not pairs:
            log.error("No pairs matched filter %s", pair_filter)
            return False
        log.info("Filtered to %d pairs: %s", len(pairs), [p.pair_id for p in pairs])

    all_folds: list[FoldResult] = []
    for pair in pairs:
        log.info("Evaluating pair %s …", pair.pair_id)
        folds = _evaluate_pair(pair)
        all_folds.extend(folds)

    if not all_folds:
        log.error("No fold results produced — check that price data exists in the DB.")
        return False

    aggregate = _aggregate(all_folds)
    gate_passed = aggregate["v4"] > aggregate["v0"] + GATE_MARGIN

    output_path = Path(__file__).parents[2] / "research" / "fm_gate_results.csv"
    _write_csv(all_folds, aggregate, gate_passed, output_path)

    log.info("")
    log.info("=" * 70)
    log.info("GATE RESULT:  %s", "✅  PASS" if gate_passed else "❌  FAIL")
    log.info("  V0 baseline aggregate Sharpe: %.4f", aggregate["v0"])
    log.info(
        "  V1 +TimesFM  aggregate Sharpe: %.4f  (Δ %+.4f)",
        aggregate["v1"],
        aggregate["v1"] - aggregate["v0"],
    )
    log.info(
        "  V2 +Kronos   aggregate Sharpe: %.4f  (Δ %+.4f)",
        aggregate["v2"],
        aggregate["v2"] - aggregate["v0"],
    )
    log.info(
        "  V3 +Chronos  aggregate Sharpe: %.4f  (Δ %+.4f)",
        aggregate["v3"],
        aggregate["v3"] - aggregate["v0"],
    )
    log.info(
        "  V4 combined  aggregate Sharpe: %.4f  (Δ %+.4f)",
        aggregate["v4"],
        aggregate["v4"] - aggregate["v0"],
    )
    log.info("=" * 70)

    if gate_passed:
        log.info("")
        log.info("Gate PASSED. FM overlays are enabled.")
        log.info("Next steps:")
        if not tfm_real():
            log.info("  pip install timesfm[torch]       → enables real TimesFM for V1")
        if not chronos_real():
            log.info(
                "  pip install chronos-forecasting  → enables real Chronos-2 for V3"
            )
        if not kronos_real():
            log.info(
                "  git clone https://github.com/shiyu-coder/Kronos && pip install -e Kronos/"
            )
            log.info("                                   → enables real Kronos for V2")
    else:
        log.info("")
        log.info("Gate FAILED. FM overlays are NOT enabled (Priority 11 skipped).")
        log.info(
            "V4 combined Sharpe %.4f did not exceed V0 %.4f by margin %.4f.",
            aggregate["v4"],
            aggregate["v0"],
            GATE_MARGIN,
        )
        if not (tfm_real() and chronos_real() and kronos_real()):
            log.info("")
            log.info("NOTE: proxy implementations were used for some FM models.")
            log.info("Install the real packages and re-run the gate — actual FM models")
            log.info("may produce different results:")
            if not tfm_real():
                log.info("  pip install timesfm[torch]")
            if not chronos_real():
                log.info("  pip install chronos-forecasting")
            if not kronos_real():
                log.info("  git clone https://github.com/shiyu-coder/Kronos")

    return gate_passed


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Priority 11 Foundation Model Gate Test"
    )
    parser.add_argument(
        "--pairs",
        default="",
        help="Comma-separated pair IDs to evaluate (default: all from strategy_e_pairs.json)",
    )
    args = parser.parse_args()

    pair_filter = [p.strip() for p in args.pairs.split(",") if p.strip()] or None
    passed = run_gate(pair_filter=pair_filter)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
