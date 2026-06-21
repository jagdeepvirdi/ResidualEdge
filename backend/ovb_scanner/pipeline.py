import logging
from datetime import datetime, timezone

from sqlalchemy import func, select

import publisher
from db.connection import get_engine
from db.models import ovb_results, pipeline_runs
from ovb_scanner.scanner import run_ovb_scan

log = logging.getLogger(__name__)
STAGE = "OVB Scanner"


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
    publisher.publish_event(STAGE, "running", message="rolling OVB regressions")
    log.info("[%s] starting", STAGE)

    try:
        n = run_ovb_scan()

        with get_engine().connect() as conn:
            flagged = conn.execute(
                select(func.count()).select_from(ovb_results)
                .where(ovb_results.c.flagged.is_(True))
            ).scalar() or 0

        msg = f"windows={n} outliers={flagged}"
        publisher.publish_event(STAGE, "done", rows_processed=n, message=msg)
        _log_run("done", n, message=msg)
        log.info("[%s] complete — %s", STAGE, msg)
        return {"stage": STAGE, "status": "done", "rows": n, "flagged": flagged}

    except Exception as exc:
        log.exception("[%s] failed: %s", STAGE, exc)
        publisher.publish_event(STAGE, "error", message=str(exc))
        _log_run("error", error=str(exc))
        raise
