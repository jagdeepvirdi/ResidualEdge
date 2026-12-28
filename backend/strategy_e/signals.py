"""
Strategy E — Daily z-score signal engine.

compute_signals(pairs) → list[PairSignal]

The hedge_ratio is ALWAYS read from the frozen PairConfig (set at training time).
It is never recomputed from live price history to prevent look-ahead bias and
silent pair-direction flips.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

log = logging.getLogger(__name__)

_SIGNAL_LONG_A = "LONG_A_SHORT_B"
_SIGNAL_SHORT_A = "SHORT_A_LONG_B"
_SIGNAL_EXIT = "EXIT"
_SIGNAL_STOP = "STOP"
_SIGNAL_HOLD = "HOLD"


_Z_HIST = 30  # rolling z-score bars to include in z_history (for spread chart)


@dataclass
class PairSignal:
    pair_id: str
    symbol_a: str
    symbol_b: str
    z_score: float
    signal: str  # LONG_A_SHORT_B | SHORT_A_LONG_B | EXIT | STOP | HOLD
    spread: float
    spread_mean: float
    spread_std: float
    z_history: list[float] | None = None  # last _Z_HIST rolling z-scores, oldest first
    # Pair metadata from frozen config — moved here so frontend doesn't need a static map
    half_life: float = 0.0
    oos_sharpe: float = 0.0
    is_psu: bool = False
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 3.5


def _load_recent_prices(symbol: str, days: int) -> tuple[list, list[float]]:
    """Load adjusted close prices for the last `days` calendar days."""
    try:
        from sqlalchemy import select
        from db.connection import get_engine
        from db.models import adjusted_prices

        end_date = date.today()
        start_date = end_date - timedelta(
            days=days + 30
        )  # buffer for weekends/holidays
        engine = get_engine()

        with engine.connect() as conn:
            rows = conn.execute(
                select(adjusted_prices.c.trade_date, adjusted_prices.c.close_adj)
                .where(adjusted_prices.c.symbol == symbol)
                .where(adjusted_prices.c.trade_date >= start_date)
                .where(adjusted_prices.c.trade_date <= end_date)
                .where(adjusted_prices.c.close_adj.isnot(None))
                .order_by(adjusted_prices.c.trade_date)
            ).fetchall()

        dates = [r.trade_date for r in rows]
        prices = [float(r.close_adj) for r in rows]
        return dates, prices
    except Exception as exc:
        log.debug("_load_recent_prices(%s): %s", symbol, exc)
        return [], []


def compute_signals(pairs: list) -> list[PairSignal]:
    """
    Compute current z-score signals for all PairConfig objects.

    Window = max(20, 4 × half_life) trading days.
    Hedge ratio is ALWAYS taken from the frozen PairConfig — never recomputed.
    Pairs with insufficient data are logged as WARNING and skipped.

    Returns a list of PairSignal, one per pair with sufficient data.
    """
    results: list[PairSignal] = []

    for pair in pairs:
        _check_param_staleness(pair)

        window = max(20, int(pair.half_life * 4))
        dates_a, prices_a = _load_recent_prices(pair.symbol_a, window + 60)
        dates_b, prices_b = _load_recent_prices(pair.symbol_b, window + 60)

        if not prices_a or not prices_b:
            log.warning(
                "compute_signals: no price data for %s — skipping", pair.pair_id
            )
            continue

        # Align on common dates
        map_a = dict(zip(dates_a, prices_a))
        map_b = dict(zip(dates_b, prices_b))
        common = sorted(set(map_a) & set(map_b))

        if len(common) < window + 1:
            log.warning(
                "compute_signals: %s has %d common dates (need %d) — skipping",
                pair.pair_id,
                len(common),
                window + 1,
            )
            continue

        recent = common[-(window + _Z_HIST) :]
        close_a = np.array([map_a[d] for d in recent])
        close_b = np.array([map_b[d] for d in recent])

        # Spread with FROZEN hedge ratio
        spread = close_a - pair.hedge_ratio * close_b

        # Rolling z-score for each of the last _Z_HIST bars (no look-ahead).
        # Each zh[i] uses only the preceding `window` bars as context.
        zh: list[float] = []
        for _i in range(window, len(spread)):
            _seg = spread[_i - window : _i]
            _mu, _sigma = float(_seg.mean()), float(_seg.std())
            zh.append(
                round(float(spread[_i] - _mu) / _sigma, 4) if _sigma > 1e-9 else 0.0
            )

        current_spread = float(spread[-1])
        spread_mean = float(spread[-(window + 1) : -1].mean())
        spread_std = float(spread[-(window + 1) : -1].std())

        if spread_std < 1e-9:
            log.warning("compute_signals: %s spread std ≈ 0 — skipping", pair.pair_id)
            continue

        z = zh[-1] if zh else (current_spread - spread_mean) / spread_std

        if z < -pair.entry_z:
            signal = _SIGNAL_LONG_A
        elif z > pair.entry_z:
            signal = _SIGNAL_SHORT_A
        elif abs(z) < pair.exit_z:
            signal = _SIGNAL_EXIT
        elif abs(z) > pair.stop_z:
            signal = _SIGNAL_STOP
        else:
            signal = _SIGNAL_HOLD

        log.info(
            "Signal %s: z=%.3f → %s  (spread=%.4f μ=%.4f σ=%.4f)",
            pair.pair_id,
            z,
            signal,
            current_spread,
            spread_mean,
            spread_std,
        )

        results.append(
            PairSignal(
                pair_id=pair.pair_id,
                symbol_a=pair.symbol_a,
                symbol_b=pair.symbol_b,
                z_score=round(z, 4),
                signal=signal,
                spread=round(current_spread, 4),
                spread_mean=round(spread_mean, 4),
                spread_std=round(spread_std, 4),
                z_history=zh,
                half_life=pair.half_life,
                oos_sharpe=pair.oos_sharpe,
                is_psu=getattr(pair, "is_psu", False),
                entry_z=pair.entry_z,
                exit_z=pair.exit_z,
                stop_z=pair.stop_z,
            )
        )

    return results


def _check_param_staleness(pair) -> None:
    """Warn if pair params are older than STRATEGY_E_PAIRS_MAX_AGE_DAYS."""
    import config

    if not pair.params_computed_through:
        return
    try:
        age = (date.today() - date.fromisoformat(pair.params_computed_through)).days
        max_age = getattr(config, "STRATEGY_E_PAIRS_MAX_AGE_DAYS", 180)
        if age > max_age:
            log.warning(
                "Pair %s: params %d days old (limit=%d). Re-run scan_pairs() to refresh.",
                pair.pair_id,
                age,
                max_age,
            )
    except ValueError:
        pass
