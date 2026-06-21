"""
Strategy B pipeline runner: wraps the engine with pub/sub status events.
"""
import logging

from publisher import publish_event, publish_strategy_b_state
from strategy_b.engine import run_strategy_b

log = logging.getLogger(__name__)

STAGE = "Strategy B · Capital Compounder"


def run_strategy_b_pipeline() -> None:
    """
    Run one full Strategy B cycle and broadcast results to the SSE server.
    Emits running → done (or error) pipeline events for the dashboard.
    """
    publish_event(STAGE, "running", message="Elastic-Net scoring started")
    try:
        snapshot = run_strategy_b()
        publish_strategy_b_state(snapshot)
        publish_event(
            STAGE,
            "done",
            rows_processed=snapshot.n_scored,
            message=(
                f"top={len(snapshot.holdings)} "
                f"α={snapshot.en_alpha} "
                f"l1={snapshot.en_l1_ratio}"
            ),
        )
        log.info("Strategy B pipeline complete — %s", STAGE)
    except Exception as exc:
        log.exception("Strategy B pipeline failed")
        publish_event(STAGE, "error", message=str(exc))
        raise
