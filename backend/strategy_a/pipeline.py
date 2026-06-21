"""
Strategy A pipeline runner: wraps the engine with pub/sub status events
so the frontend Pipeline Monitor reflects each stage of the cycle.
"""
import logging

from publisher import publish_event, publish_strategy_a_state
from strategy_a.engine import run_strategy_a

log = logging.getLogger(__name__)

STAGE = "Strategy A · Residual Engine"


def run_strategy_a_pipeline() -> None:
    """
    Run one full Strategy A cycle and broadcast results to the SSE server.
    Emits running → done (or error) pipeline events for the dashboard.
    """
    publish_event(STAGE, "running", message="Orthogonalization started")
    try:
        snapshot = run_strategy_a()
        publish_strategy_a_state(snapshot)
        publish_event(
            STAGE,
            "done",
            rows_processed=snapshot.n_symbols,
            message=(
                f"outliers={snapshot.n_outliers} "
                f"pairs={len(snapshot.pairs)} "
                f"β={snapshot.portfolio_beta:+.3f}"
            ),
        )
        log.info("Strategy A pipeline complete — %s", STAGE)
    except Exception as exc:
        log.exception("Strategy A pipeline failed")
        publish_event(STAGE, "error", message=str(exc))
        raise
