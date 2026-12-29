"""
Strategy E engine: load pairs → compute signals → process paper positions → snapshot.

SAFETY: never calls a broker endpoint.  All position tracking is paper-only via
paper_tracker.py (STRATEGY_E_LIVE_ORDERS_ENABLED = False, hardcoded).
Integration test: backend/tests/test_strategy_e_safety.py
"""

import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class StrategyESnapshot:
    pairs: list  # list[PairConfig]
    signals: list  # list[PairSignal]
    positions: list  # list[dict] — open paper positions
    n_pairs: int
    n_active: int  # open positions count
    n_entered: int  # positions opened this cycle
    n_closed: int  # positions closed this cycle


def run_strategy_e() -> StrategyESnapshot:
    """
    Full Strategy E cycle:
      1. Load deployed pair configs from strategy_e_pairs.json
      2. Compute z-score signals for each pair
      3. Process signals against open paper positions
      4. Return snapshot for dashboard

    Never calls a broker endpoint.
    """
    import config
    from strategy_e.cointegration import load_pairs_from_config
    from strategy_e.signals import compute_signals
    from strategy_e.paper_tracker import process_signals, get_open_positions

    log.info("Strategy E: loading pair configs")
    pairs = load_pairs_from_config()

    if not pairs:
        log.warning("Strategy E: no pairs loaded — returning empty snapshot")
        return StrategyESnapshot(
            pairs=[],
            signals=[],
            positions=[],
            n_pairs=0,
            n_active=0,
            n_entered=0,
            n_closed=0,
        )

    log.info("Strategy E: computing signals for %d pairs", len(pairs))
    signals = compute_signals(pairs)

    # Save latest signals for conviction engine
    import json
    from pathlib import Path

    e_signals_path = Path("data/signals/strategy_e_latest.json")
    e_signals_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        # Serialise first: a value that cannot be written must not truncate the file
        payload = json.dumps(
            [
                {
                    "pair_id": s.pair_id,
                    "symbol_a": s.symbol_a,
                    "symbol_b": s.symbol_b,
                    "z_score": s.z_score,
                    "signal": s.signal,
                }
                for s in signals
            ],
            indent=2,
        )
        e_signals_path.write_text(payload, encoding="utf-8")
        log.info("Saved Strategy E latest signals to %s", e_signals_path)
    except Exception as exc:
        log.error("Failed to save Strategy E signals: %s", exc)

    notional = getattr(config, "STRATEGY_E_NOTIONAL", 25000.0)
    log.info(
        "Strategy E: processing %d signals (notional ₹%.0f/leg)", len(signals), notional
    )
    n_entered, n_closed = process_signals(signals, notional_per_leg=notional)

    positions = get_open_positions()

    log.info(
        "Strategy E complete: %d pairs  %d signals  %d open  +%d entered  -%d closed",
        len(pairs),
        len(signals),
        len(positions),
        n_entered,
        n_closed,
    )
    return StrategyESnapshot(
        pairs=pairs,
        signals=signals,
        positions=positions,
        n_pairs=len(pairs),
        n_active=len(positions),
        n_entered=n_entered,
        n_closed=n_closed,
    )
