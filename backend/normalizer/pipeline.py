import logging
from datetime import datetime, timezone

import publisher
from db.connection import get_engine
from db.models import pipeline_runs
from normalizer.corporate_actions import compute_adjusted_prices
from normalizer.dividend_ledger import flag_credited_dividends, populate_dividend_ledger

log = logging.getLogger(__name__)
STAGE = "Survivorship / CA Normalizer"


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
    publisher.publish_event(STAGE, "running", message="computing adjusted prices")
    log.info("[%s] starting", STAGE)
    total = 0

    try:
        n = compute_adjusted_prices()
        total += n
        publisher.publish_event(STAGE, "running", rows_processed=total,
                                message=f"adjusted prices done ({n} rows)")

        n = populate_dividend_ledger()
        total += n
        publisher.publish_event(STAGE, "running", rows_processed=total,
                                message=f"dividend ledger ({n} entries)")

        n = flag_credited_dividends()
        publisher.publish_event(STAGE, "done", rows_processed=total,
                                message=f"flagged {n} credited dividends")

        _log_run("done", total)
        log.info("[%s] complete — %d rows", STAGE, total)
        return {"stage": STAGE, "status": "done", "rows": total}

    except Exception as exc:
        log.exception("[%s] failed: %s", STAGE, exc)
        publisher.publish_event(STAGE, "error", message=str(exc))
        _log_run("error", total, error=str(exc))
        raise
