"""
Phase 1 — Ingestion stage orchestrator.
Emits SSE events at each sub-step; writes to pipeline_runs for audit.
"""
import logging
from datetime import datetime, timezone

import publisher
from db.connection import get_engine
from db.models import pipeline_runs
from ingestion.equity_universe import load_universe
from ingestion.macro_fetcher import fetch_macro_data
from ingestion.ohlcv_fetcher import fetch_corporate_actions, fetch_ohlcv

log = logging.getLogger(__name__)
STAGE = "Data Ingestion"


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
    publisher.publish_event(STAGE, "running", message="loading equity universe")
    log.info("[%s] starting", STAGE)
    total = 0

    try:
        n = load_universe()
        total += n
        publisher.publish_event(STAGE, "running", rows_processed=total,
                                message=f"universe loaded ({n} equities — incl. delisted)")

        log.info("[%s] fetching OHLCV", STAGE)

        def _progress(done: int, of: int) -> None:
            publisher.publish_event(STAGE, "running", rows_processed=total,
                                    message=f"OHLCV {min(done, of)}/{of} symbols")

        n = fetch_ohlcv(progress_cb=_progress)
        total += n
        publisher.publish_event(STAGE, "running", rows_processed=total,
                                message=f"OHLCV done ({n} rows)")

        log.info("[%s] fetching corporate actions", STAGE)
        n = fetch_corporate_actions()
        total += n
        publisher.publish_event(STAGE, "running", rows_processed=total,
                                message=f"corporate actions ({n} rows)")

        log.info("[%s] fetching macro data", STAGE)
        n = fetch_macro_data()
        total += n
        publisher.publish_event(STAGE, "done", rows_processed=total,
                                message=f"macro data ({n} rows)")

        _log_run("done", total)
        log.info("[%s] complete — %d total rows", STAGE, total)
        return {"stage": STAGE, "status": "done", "rows": total}

    except Exception as exc:
        log.exception("[%s] failed: %s", STAGE, exc)
        publisher.publish_event(STAGE, "error", message=str(exc))
        _log_run("error", total, error=str(exc))
        raise
