"""
Strategy E — Cointegration Scanner and Health Checker.

scan_pairs(): Engle-Granger two-step test on sector-clustered NSE pairs.
health_check_pairs(): validates deployed pairs over the last 126 trading days.
load_pairs_from_config(): loads strategy_e_pairs.json (frozen params).

Safety: read-only (DB reads + statsmodels computation). No broker calls.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

_PAIRS_CONFIG_PATH = (
    Path(__file__).parents[2] / "data" / "config" / "strategy_e_pairs.json"
)

# Sector-clustered candidate pairs for the weekly scanner.
# Cointegration across unrelated sectors is mostly spurious — only
# same-sector peers with shared fundamental drivers are tested.
_SECTOR_CANDIDATE_PAIRS: list[tuple[str, str]] = [
    # Steel / Metals
    ("JINDALSTEL", "TATASTEEL"),
    ("JINDALSTEL", "SAIL"),
    ("TATASTEEL", "SAIL"),
    ("NMDC", "TATASTEEL"),
    ("NMDC", "SAIL"),
    # PSU Banks
    ("BANKBARODA", "CANBK"),
    ("BANKINDIA", "SBIN"),
    ("BANKBARODA", "BANKINDIA"),
    ("CANBK", "BANKINDIA"),
    # PSU Infrastructure / Railways
    ("IRCON", "IRFC"),
    ("IRCON", "RVNL"),
    ("IRFC", "RVNL"),
    ("IRCTC", "CONCOR"),
    # Power / Utilities
    ("NTPC", "POWERGRID"),
    ("NHPC", "SJVN"),
    ("TATAPOWER", "ADANIPOWER"),
    # IT Majors
    ("TCS", "INFY"),
    ("TCS", "WIPRO"),
    ("INFY", "WIPRO"),
    ("HCLTECH", "TECHM"),
    # Private Banks
    ("HDFCBANK", "ICICIBANK"),
    ("AXISBANK", "ICICIBANK"),
    ("KOTAKBANK", "HDFCBANK"),
    # Pharma
    ("SUNPHARMA", "CIPLA"),
    ("DRREDDY", "LUPIN"),
    # Cement
    ("ULTRACEMCO", "SHREECEM"),
    ("AMBUJACEM", "ACC"),
]


@dataclass
class PairConfig:
    pair_id: str
    symbol_a: str
    symbol_b: str
    hedge_ratio: float  # OLS coeff: price_a ≈ α + β × price_b (frozen at training)
    half_life: float  # mean-reversion half-life in trading days
    oos_sharpe: float  # out-of-sample Sharpe on simulated paper entries
    is_psu: bool = False  # True when ≥1 leg is a PSU (correlated policy/election risk)
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 3.5
    params_computed_through: str = (
        ""  # ISO date; warn if > STRATEGY_E_PAIRS_MAX_AGE_DAYS old
    )


@dataclass
class HealthResult:
    pair_id: str
    symbol_a: str
    symbol_b: str
    p_value: float
    is_healthy: bool
    checked_at: str


def load_pairs_from_config(path: Path = _PAIRS_CONFIG_PATH) -> list[PairConfig]:
    """Load deployed pair configs from JSON. Returns [] if file not found."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        pairs = [
            PairConfig(
                pair_id=p["pair_id"],
                symbol_a=p["symbol_a"],
                symbol_b=p["symbol_b"],
                hedge_ratio=float(p["hedge_ratio"]),
                half_life=float(p["half_life"]),
                oos_sharpe=float(p["oos_sharpe"]),
                is_psu=bool(p.get("is_psu", False)),
                entry_z=float(p.get("entry_z", 2.0)),
                exit_z=float(p.get("exit_z", 0.5)),
                stop_z=float(p.get("stop_z", 3.5)),
                params_computed_through=p.get("params_computed_through", ""),
            )
            for p in raw.get("pairs", [])
        ]
        _warn_stale_params(pairs)
        return pairs
    except FileNotFoundError:
        log.warning("strategy_e_pairs.json not found at %s — no pairs loaded", path)
        return []
    except Exception as exc:
        log.error("Failed to load strategy_e_pairs.json: %s", exc)
        return []


def _warn_stale_params(pairs: list[PairConfig]) -> None:
    import config

    today = date.today()
    max_age = config.STRATEGY_E_PAIRS_MAX_AGE_DAYS
    for p in pairs:
        if not p.params_computed_through:
            continue
        try:
            age = (today - date.fromisoformat(p.params_computed_through)).days
            if age > max_age:
                log.warning(
                    "Pair %s: params %d days old (limit=%d) — re-run scan_pairs() to refresh.",
                    p.pair_id,
                    age,
                    max_age,
                )
        except ValueError:
            pass


def _load_price_series(
    symbol_a: str, symbol_b: str, lookback_days: int
) -> tuple[np.ndarray, np.ndarray]:
    """Load aligned adjusted close prices from DB. Returns (close_a, close_b) or empty arrays."""
    try:
        from sqlalchemy import select
        from db.connection import get_engine
        from db.models import adjusted_prices

        end_date = date.today()
        start_date = end_date - timedelta(days=lookback_days)
        engine = get_engine()

        def _fetch(sym: str) -> dict:
            with engine.connect() as conn:
                rows = conn.execute(
                    select(adjusted_prices.c.trade_date, adjusted_prices.c.close_adj)
                    .where(adjusted_prices.c.symbol == sym)
                    .where(adjusted_prices.c.trade_date >= start_date)
                    .where(adjusted_prices.c.trade_date <= end_date)
                    .where(adjusted_prices.c.close_adj.isnot(None))
                    .order_by(adjusted_prices.c.trade_date)
                ).fetchall()
            return {r.trade_date: float(r.close_adj) for r in rows}

        prices_a = _fetch(symbol_a)
        prices_b = _fetch(symbol_b)
        common = sorted(set(prices_a) & set(prices_b))

        if len(common) < 30:
            return np.array([]), np.array([])

        return (
            np.array([prices_a[d] for d in common]),
            np.array([prices_b[d] for d in common]),
        )
    except Exception as exc:
        log.debug("_load_price_series(%s, %s): %s", symbol_a, symbol_b, exc)
        return np.array([]), np.array([])


def _compute_hedge_ratio(close_a: np.ndarray, close_b: np.ndarray) -> float:
    """OLS: close_a = α + β × close_b. Returns β."""
    X = np.column_stack([close_b, np.ones(len(close_b))])
    return float(np.linalg.lstsq(X, close_a, rcond=None)[0][0])


def _compute_half_life(spread: np.ndarray) -> float:
    """AR(1) half-life: Δspread = β × spread_lag + ε. Returns days or inf."""
    if len(spread) < 10:
        return float("inf")
    beta_ar1 = float(np.polyfit(spread[:-1], np.diff(spread), 1)[0])
    if -2.0 < beta_ar1 < 0.0:
        return -np.log(2) / np.log(1 + beta_ar1)
    return float("inf")


def _compute_oos_sharpe(
    close_a: np.ndarray,
    close_b: np.ndarray,
    hedge_ratio: float,
    entry_z: float,
    half_life: float,
) -> float:
    """Simulated paper Sharpe on the last 1/3 of data (OOS period)."""
    try:
        n = len(close_a)
        oos_a = close_a[int(n * 2 / 3) :]
        oos_b = close_b[int(n * 2 / 3) :]
        if len(oos_a) < 20:
            return 0.0

        window = max(20, int(half_life * 4))
        spread = oos_a - hedge_ratio * oos_b

        rolling_mean = np.array(
            [spread[max(0, i - window) : i].mean() for i in range(1, len(spread) + 1)]
        )
        rolling_std = np.array(
            [spread[max(0, i - window) : i].std() for i in range(1, len(spread) + 1)]
        )

        z = np.where(rolling_std > 1e-9, (spread - rolling_mean) / rolling_std, 0.0)

        position = 0
        daily_pnl: list[float] = []
        for i in range(1, len(z)):
            if position == 0:
                if z[i - 1] < -entry_z:
                    position = 1
                elif z[i - 1] > entry_z:
                    position = -1
            elif abs(z[i - 1]) < 0.5 or abs(z[i - 1]) > 3.5:
                position = 0
            ret = (spread[i] - spread[i - 1]) / (abs(spread[i - 1]) + 1e-9)
            daily_pnl.append(position * ret)

        if len(daily_pnl) < 10:
            return 0.0
        arr = np.array(daily_pnl)
        std = arr.std()
        return float(arr.mean() / std * np.sqrt(252)) if std > 1e-10 else 0.0
    except Exception:
        return 0.0


def scan_pairs(
    candidate_pairs: list[tuple[str, str]] | None = None,
    lookback_days: int = 504,
    min_sharpe: float | None = None,
    min_half_life: int = 5,
    max_half_life: int = 60,
) -> list[PairConfig]:
    """
    Engle-Granger two-step cointegration scan on sector candidate pairs.

    Args:
        candidate_pairs: list of (symbol_a, symbol_b). Defaults to _SECTOR_CANDIDATE_PAIRS.
        lookback_days:   calendar days of price history.
        min_sharpe:      OOS Sharpe floor (defaults to STRATEGY_E_MIN_SHARPE from config).
        min_half_life:   minimum mean-reversion half-life (days).
        max_half_life:   maximum mean-reversion half-life (days).

    Returns:
        list[PairConfig] passing all filters, sorted by OOS Sharpe descending.
    """
    try:
        from statsmodels.tsa.stattools import coint as eg_coint
    except ImportError:
        log.error(
            "statsmodels not installed — pip install statsmodels. scan_pairs() returning []"
        )
        return []

    import config

    p_thr = config.STRATEGY_E_COINT_PVALUE
    min_sh = min_sharpe if min_sharpe is not None else config.STRATEGY_E_MIN_SHARPE
    entry_z = config.STRATEGY_E_ENTRY_Z
    exit_z = config.STRATEGY_E_EXIT_Z
    stop_z = config.STRATEGY_E_STOP_Z
    today = date.today().isoformat()
    scan_set = candidate_pairs or _SECTOR_CANDIDATE_PAIRS

    log.info(
        "Coint scan: %d candidate pairs, lookback=%dd", len(scan_set), lookback_days
    )
    results: list[PairConfig] = []

    for sym_a, sym_b in scan_set:
        close_a, close_b = _load_price_series(sym_a, sym_b, lookback_days)
        if close_a.size < 100:
            continue
        try:
            _, p_value, _ = eg_coint(close_a, close_b)
        except Exception as exc:
            log.debug("EG test %s/%s: %s", sym_a, sym_b, exc)
            continue

        if p_value > p_thr:
            continue

        hedge = _compute_hedge_ratio(close_a, close_b)
        spread = close_a - hedge * close_b
        hl = _compute_half_life(spread)

        if not (min_half_life <= hl <= max_half_life):
            continue

        oos_sh = _compute_oos_sharpe(close_a, close_b, hedge, entry_z, hl)
        if oos_sh < min_sh:
            continue

        results.append(
            PairConfig(
                pair_id=f"{sym_a}_{sym_b}",
                symbol_a=sym_a,
                symbol_b=sym_b,
                hedge_ratio=round(hedge, 4),
                half_life=round(hl, 1),
                oos_sharpe=round(oos_sh, 4),
                entry_z=entry_z,
                exit_z=exit_z,
                stop_z=stop_z,
                params_computed_through=today,
            )
        )
        log.info(
            "Pass %s/%s: p=%.4f hl=%.1fd OOS Sharpe=%.3f",
            sym_a,
            sym_b,
            p_value,
            hl,
            oos_sh,
        )

    results.sort(key=lambda x: x.oos_sharpe, reverse=True)
    log.info("Coint scan done: %d/%d passed", len(results), len(scan_set))
    return results


def health_check_pairs(
    pairs: list[PairConfig],
    lookback_days: int = 180,
) -> list[HealthResult]:
    """
    Re-run Engle-Granger on each deployed pair using recent price history (~126 trading days).
    Returns HealthResult per pair; is_healthy=False if p-value > STRATEGY_E_HEALTH_PVALUE_WARN.
    """
    try:
        from statsmodels.tsa.stattools import coint as eg_coint
    except ImportError:
        log.error("statsmodels not installed — health_check_pairs() returning []")
        return []

    import config

    warn_thr = config.STRATEGY_E_HEALTH_PVALUE_WARN
    today = date.today().isoformat()
    results: list[HealthResult] = []

    for pair in pairs:
        close_a, close_b = _load_price_series(
            pair.symbol_a, pair.symbol_b, lookback_days
        )

        if close_a.size < 30:
            log.warning(
                "Health %s: insufficient data (%d rows) → UNHEALTHY",
                pair.pair_id,
                close_a.size,
            )
            results.append(
                HealthResult(
                    pair.pair_id, pair.symbol_a, pair.symbol_b, 1.0, False, today
                )
            )
            continue

        try:
            _, p_value, _ = eg_coint(close_a, close_b)
        except Exception as exc:
            log.warning("Health %s: EG test failed (%s) → UNHEALTHY", pair.pair_id, exc)
            results.append(
                HealthResult(
                    pair.pair_id, pair.symbol_a, pair.symbol_b, 1.0, False, today
                )
            )
            continue

        is_healthy = p_value <= warn_thr
        if not is_healthy:
            log.warning(
                "Coint health WARNING: %s — p=%.4f > %.4f (may have broken cointegration)",
                pair.pair_id,
                p_value,
                warn_thr,
            )
        else:
            log.info("Health %s: p=%.4f ✓", pair.pair_id, p_value)

        results.append(
            HealthResult(
                pair.pair_id,
                pair.symbol_a,
                pair.symbol_b,
                round(p_value, 6),
                is_healthy,
                today,
            )
        )

    return results
