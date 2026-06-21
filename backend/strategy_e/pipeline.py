"""
Strategy E pipeline: SSE-facing orchestrator.

Call run_strategy_e_pipeline() from the scheduler (daily 16:05 IST,
after EOD L1 data refresh).  Emits SSE stage events at each step.

Safety: see engine.py and paper_tracker.py. No broker calls.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def run_strategy_e_pipeline() -> None:
    """
    Full Strategy E cycle with SSE stage events.

    Stages emitted:
      Pair Config Load  → running / done / error
      Signal Engine     → running / done / error
      Paper Tracker     → running / done / error
      Strategy E        → done / error  (summary event)
    """
    from publisher import publish_event, publish_strategy_e_state

    try:
        snapshot = _run_with_stages()
        publish_strategy_e_state(snapshot)
        publish_event(
            "Strategy E", "done",
            message=(
                f"{snapshot.n_active} open | "
                f"+{snapshot.n_entered} entered | "
                f"-{snapshot.n_closed} closed"
            ),
        )
        log.info("[Strategy E Pipeline] complete: %s", _summary(snapshot))
    except Exception as exc:
        log.error("[Strategy E Pipeline] FAILED: %s", exc, exc_info=True)
        _try_publish_error("Strategy E", exc)


def _run_with_stages():
    from publisher import publish_event
    from strategy_e.cointegration import load_pairs_from_config
    from strategy_e.signals import compute_signals
    from strategy_e.paper_tracker import process_signals, get_open_positions
    from strategy_e.engine import StrategyESnapshot
    import config

    publish_event("Pair Config Load", "running")
    pairs = load_pairs_from_config()
    publish_event("Pair Config Load", "done",
                  rows_processed=len(pairs),
                  message=f"{len(pairs)} pairs loaded")

    publish_event("Signal Engine", "running")
    signals = compute_signals(pairs)
    publish_event("Signal Engine", "done",
                  rows_processed=len(signals),
                  message=f"{len(signals)} signals computed")

    publish_event("Paper Tracker", "running")
    notional = getattr(config, "STRATEGY_E_NOTIONAL", 25000.0)
    n_entered, n_closed = process_signals(signals, notional_per_leg=notional)
    positions = get_open_positions()
    publish_event("Paper Tracker", "done",
                  message=f"+{n_entered} opened  -{n_closed} closed  {len(positions)} active")

    return StrategyESnapshot(
        pairs=pairs, signals=signals, positions=positions,
        n_pairs=len(pairs), n_active=len(positions),
        n_entered=n_entered, n_closed=n_closed,
    )


def _summary(snap) -> str:
    return (f"pairs={snap.n_pairs}  signals={len(snap.signals)}  "
            f"active={snap.n_active}  entered={snap.n_entered}  closed={snap.n_closed}")


def _try_publish_error(stage: str, exc: Exception) -> None:
    try:
        from publisher import publish_event
        publish_event(stage, "error", message=str(exc))
    except Exception:
        pass
