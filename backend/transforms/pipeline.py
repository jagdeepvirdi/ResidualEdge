import logging
from datetime import datetime, timezone

import publisher
from db.connection import get_engine
from db.models import pipeline_runs
from transforms.log_normal import compute_log_features

log = logging.getLogger(__name__)
STAGE = "Log-Transform"


def _log_run(status: str, rows: int = 0, message: str = "", error: str = "") -> None:
    with get_engine().begin() as conn:
        conn.execute(pipeline_runs.insert(), {
            "stage":          STAGE,
            "status":         status,
            "started_at":     datetime.now(tz=timezone.utc),
            "completed_at":   datetime.now(tz=timezone.utc),
            "rows_processed": rows,
            "message":        message or None,
            "error_text":     error or None,
        })


def run() -> dict:
    publisher.publish_event(STAGE, "running", message="computing log features")
    log.info("[%s] starting", STAGE)

    try:
        n = compute_log_features()
        publisher.publish_event(STAGE, "done", rows_processed=n,
                                message=f"log(volume, adtv, market_cap) — {n} rows")
        _log_run("done", n)
        log.info("[%s] complete — %d rows", STAGE, n)
        return {"stage": STAGE, "status": "done", "rows": n}

    except Exception as exc:
        log.exception("[%s] failed: %s", STAGE, exc)
        publisher.publish_event(STAGE, "error", message=str(exc))
        _log_run("error", error=str(exc))
        raise
