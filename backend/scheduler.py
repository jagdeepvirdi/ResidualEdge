"""
Daily cron scheduler for ResidualEdge — APScheduler BackgroundScheduler.

Jobs (all times IST / Asia/Kolkata):
  06:00  job_renew_access_token  — Playwright TOTP login, refreshes KITE_ACCESS_TOKEN
  09:15  job_morning_pipeline    — Risk gatekeeper run, publishes SSE status
  16:00  job_eod_pipeline        — EOD gatekeeper run + SSE broadcast

Run standalone (keeps the process alive):
    python scheduler.py

Or import and call start_scheduler() / stop_scheduler() from a FastAPI lifespan.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from datetime import datetime

from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

log = logging.getLogger(__name__)

_IST = "Asia/Kolkata"
_scheduler: BackgroundScheduler | None = None


# ---------------------------------------------------------------------------
# Job implementations
# ---------------------------------------------------------------------------


def job_renew_access_token() -> None:
    """06:00 IST — renew Kite Connect access_token via Playwright TOTP.

    Retries up to 3 times with a 5-minute wait between attempts.
    Sends a Telegram alert if all attempts fail so the operator can intervene
    before the 09:15 morning pipeline runs against an expired token.
    """
    log.info("[SCHEDULER] job_renew_access_token: starting")

    _MAX_ATTEMPTS = 3
    _RETRY_DELAY_S = 300  # 5 minutes
    last_exc: Exception | None = None

    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            from execution.kite_client import renew_access_token
            from publisher import publish_event

            publish_event(
                "Token Renewal",
                "running",
                message=f"TOTP login starting (attempt {attempt}/{_MAX_ATTEMPTS})",
            )
            asyncio.run(renew_access_token())
            publish_event("Token Renewal", "done", message="access_token refreshed")
            log.info(
                "[SCHEDULER] job_renew_access_token: complete (attempt %d)", attempt
            )
            return  # success — exit early

        except Exception as exc:
            last_exc = exc
            log.warning(
                "[SCHEDULER] job_renew_access_token: attempt %d/%d failed — %s",
                attempt,
                _MAX_ATTEMPTS,
                exc,
            )
            _try_publish_error("Token Renewal", exc)
            if attempt < _MAX_ATTEMPTS:
                log.info(
                    "[SCHEDULER] job_renew_access_token: retrying in %ds",
                    _RETRY_DELAY_S,
                )
                time.sleep(_RETRY_DELAY_S)

    # All attempts exhausted — alert operator before 09:15 pipeline fires
    log.error(
        "[SCHEDULER] job_renew_access_token: ALL %d attempts failed — %s",
        _MAX_ATTEMPTS,
        last_exc,
    )
    try:
        from notifier import send_message

        send_message(
            "🚨 <b>TOKEN RENEWAL FAILED</b>\n"
            f"All {_MAX_ATTEMPTS} TOTP login attempts exhausted.\n"
            f"Error: {last_exc}\n"
            "Morning pipeline at 09:15 IST will use an expired token — "
            "<b>manual intervention required.</b>"
        )
    except Exception:
        pass


def job_morning_pipeline() -> None:
    """09:15 IST — ingestion placeholder + risk gatekeeper run."""
    log.info("[SCHEDULER] job_morning_pipeline: starting")
    try:
        from publisher import publish_event

        publish_event("Morning Pipeline", "running", message="09:15 IST trigger")

        from ingestion.equity_universe import refresh_from_niftyindices
        from ingestion.ohlcv_fetcher import fetch_nse_universe, fetch_fundamentals

        publish_event(
            "Universe Refresh",
            "running",
            message="downloading nifty500 constituent list",
        )
        # no_refresh=True — use today's cached list if already downloaded; avoids hammering niftyindices.com
        n_equities = refresh_from_niftyindices(index="nifty500", no_refresh=True)
        publish_event(
            "Universe Refresh",
            "done",
            rows_processed=n_equities,
            message=f"{n_equities} equities upserted",
        )

        publish_event(
            "OHLCV Fetch", "running", message="2yr daily prices for all symbols"
        )
        n_ohlcv = fetch_nse_universe()
        publish_event(
            "OHLCV Fetch",
            "done",
            rows_processed=n_ohlcv,
            message=f"{n_ohlcv} OHLCV rows upserted",
        )

        publish_event("Fundamentals Fetch", "running")
        fetch_fundamentals()
        publish_event(
            "Data Ingestion", "done", message="universe + OHLCV + fundamentals complete"
        )

        _run_and_broadcast_gatekeeper()
        publish_event("Morning Pipeline", "done")

    except Exception as exc:
        log.error("[SCHEDULER] job_morning_pipeline: FAILED — %s", exc)
        _try_publish_error("Morning Pipeline", exc)


def job_eod_pipeline() -> None:
    """16:00 IST — EOD gatekeeper run and SSE broadcast."""
    log.info("[SCHEDULER] job_eod_pipeline: starting")
    try:
        from publisher import publish_event

        publish_event("EOD Pipeline", "running", message="16:00 IST trigger")
        _run_and_broadcast_gatekeeper()
        publish_event("EOD Pipeline", "done")

    except Exception as exc:
        log.error("[SCHEDULER] job_eod_pipeline: FAILED — %s", exc)
        _try_publish_error("EOD Pipeline", exc)


def job_strategy_e_pipeline() -> None:
    """16:05 IST (daily) — Strategy E signal engine + paper tracker."""
    log.info("[SCHEDULER] job_strategy_e_pipeline: starting")
    try:
        from strategy_e.pipeline import run_strategy_e_pipeline

        run_strategy_e_pipeline()
        log.info("[SCHEDULER] job_strategy_e_pipeline: complete")
    except Exception as exc:
        log.error("[SCHEDULER] job_strategy_e_pipeline: FAILED — %s", exc)
        _try_publish_error("Strategy E Pipeline", exc)


def job_macro_pipeline() -> None:
    """16:02 IST (daily) — Macro sector scoring pipeline."""
    log.info("[SCHEDULER] job_macro_pipeline: starting")
    try:
        from macro.sector_scores import compute_sector_scores

        compute_sector_scores()
        log.info("[SCHEDULER] job_macro_pipeline: complete")
    except Exception as exc:
        log.error("[SCHEDULER] job_macro_pipeline: FAILED — %s", exc)
        _try_publish_error("Macro Pipeline", exc)


def job_conviction_pipeline() -> None:
    """16:10 IST (daily) — Conviction engine pipeline."""
    log.info("[SCHEDULER] job_conviction_pipeline: starting")
    try:
        from conviction.engine import run_conviction_pipeline

        run_conviction_pipeline()
        log.info("[SCHEDULER] job_conviction_pipeline: complete")
    except Exception as exc:
        log.error("[SCHEDULER] job_conviction_pipeline: FAILED — %s", exc)
        _try_publish_error("Conviction Pipeline", exc)


def job_brahma_pipeline() -> None:
    """18:00 IST (daily) — Brahma-AI scrape → LLM extraction → scoring → alerts."""
    log.info("[SCHEDULER] job_brahma_pipeline: starting")
    try:
        from strategy_d.pipeline import run_brahma_pipeline

        success = run_brahma_pipeline()
        status = "complete" if success else "finished with errors"
        log.info("[SCHEDULER] job_brahma_pipeline: %s", status)
    except Exception as exc:
        log.error("[SCHEDULER] job_brahma_pipeline: FAILED — %s", exc)
        _try_publish_error("Brahma-AI Pipeline", exc)


def job_daily_brief() -> None:
    """07:00 IST (Mon-Fri) — AI pre-market research brief loop."""
    log.info("[SCHEDULER] job_daily_brief: starting")
    try:
        from research.run_daily_brief import run_research_pipeline

        run_research_pipeline()
        log.info("[SCHEDULER] job_daily_brief: complete")
    except Exception as exc:
        log.error("[SCHEDULER] job_daily_brief: FAILED — %s", exc)
        _try_publish_error("Daily Brief Research", exc)


def job_coint_health_check() -> None:
    """Sunday 20:00 IST — weekly Engle-Granger health check on deployed pairs."""
    log.info("[SCHEDULER] job_coint_health_check: starting")
    try:
        import json
        from pathlib import Path
        from publisher import publish_event
        from strategy_e.cointegration import load_pairs_from_config, health_check_pairs
        from publisher import publish_coint_health

        publish_event(
            "Coint Health Check", "running", message="Weekly EG health check starting"
        )
        pairs = load_pairs_from_config()
        results = health_check_pairs(pairs)

        # Write latest results for frontend to read at startup
        health_path = Path("data/signals/coint_health_latest.json")
        health_path.parent.mkdir(parents=True, exist_ok=True)
        health_path.write_text(
            json.dumps(
                [
                    {
                        "pair_id": r.pair_id,
                        "p_value": r.p_value,
                        "is_healthy": r.is_healthy,
                        "checked_at": r.checked_at,
                    }
                    for r in results
                ],
                indent=2,
            ),
            encoding="utf-8",
        )

        publish_coint_health(results)
        unhealthy = [r for r in results if not r.is_healthy]
        if unhealthy:
            publish_event(
                "Coint Health Check",
                "done",
                message=(
                    f"⚠ {len(unhealthy)} pair(s) degraded: "
                    + ", ".join(r.pair_id for r in unhealthy)
                ),
            )
        else:
            publish_event(
                "Coint Health Check",
                "done",
                rows_processed=len(results),
                message=f"All {len(results)} pairs healthy",
            )

        log.info(
            "[SCHEDULER] job_coint_health_check: complete (%d/%d healthy)",
            len(results) - len(unhealthy),
            len(results),
        )
    except Exception as exc:
        log.error("[SCHEDULER] job_coint_health_check: FAILED — %s", exc)
        _try_publish_error("Coint Health Check", exc)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_and_broadcast_gatekeeper() -> None:
    """Run gatekeeper over Strategy B holdings and POST results to SSE."""
    import json
    from pathlib import Path

    import config
    from risk.gatekeeper import run_gatekeeper
    from publisher import publish_gatekeeper_state

    # Load symbols from the live holdings file committed via CSV import / rebalancer.
    # This ensures the gatekeeper checks the stocks that actually hold real capital.
    holdings_path = Path("data/portfolios/holdings_b.json")
    symbols: list[str] = []
    if holdings_path.exists():
        try:
            with open(holdings_path, "r", encoding="utf-8") as f:
                holdings = json.load(f)
            symbols = [h.get("tkr", "") for h in holdings if h.get("tkr")]
        except Exception as exc:
            log.warning(
                "_run_and_broadcast_gatekeeper: could not read holdings_b.json — %s",
                exc,
            )

    if not symbols:
        log.warning(
            "_run_and_broadcast_gatekeeper: holdings_b.json empty or missing — "
            "falling back to top-30 Nifty 500 universe"
        )
        symbols = config.NIFTY_500_UNIVERSE[:30]

    log.info(
        "_run_and_broadcast_gatekeeper: checking %d symbols from %s",
        len(symbols),
        "holdings_b.json" if holdings_path.exists() else "universe fallback",
    )
    results = run_gatekeeper(symbols)
    publish_gatekeeper_state(results)


def _try_publish_error(stage: str, exc: Exception) -> None:
    try:
        from publisher import publish_event

        publish_event(stage, "error", message=str(exc))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

_last_runs: dict[str, str] = {}


def _job_listener(event):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if event.exception:
        _last_runs[event.job_id] = f"FAILED at {ts}: {event.exception}"
    else:
        _last_runs[event.job_id] = f"SUCCESS at {ts}"


def get_status() -> dict:
    global _scheduler
    if _scheduler is None or not _scheduler.running:
        return {"status": "stopped", "jobs": [], "logs": []}

    jobs = []
    for job in _scheduler.get_jobs():
        jobs.append(
            {
                "id": job.id,
                "name": job.name,
                "next_run": job.next_run_time.strftime("%Y-%m-%d %H:%M:%S")
                if job.next_run_time
                else None,
                "last_run": _last_runs.get(job.id, "Never"),
                "trigger": str(job.trigger),
            }
        )

    # Read last 10 lines of logs
    logs = []
    log_path = "data/logs/scheduler.log"
    if os.path.exists(log_path):
        try:
            with open(log_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
                logs = [line.strip() for line in lines[-10:]]
        except Exception:
            pass

    return {"status": "running", "jobs": jobs, "logs": logs}


def start_scheduler() -> BackgroundScheduler:
    global _scheduler

    if _scheduler is not None and _scheduler.running:
        log.info("[SCHEDULER] Already running — skipping start")
        return _scheduler

    # Ensure log directory and FileHandler are set up
    try:
        os.makedirs("data/logs", exist_ok=True)
        fh = logging.FileHandler("data/logs/scheduler.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s"))
        # Add handler to scheduler logger and root logger
        logging.getLogger().addHandler(fh)
        log.addHandler(fh)
    except Exception as exc:
        print(f"Failed to set up scheduler logging: {exc}")

    _scheduler = BackgroundScheduler(timezone=_IST)

    _scheduler.add_job(
        job_renew_access_token,
        CronTrigger(hour=6, minute=0, timezone=_IST),
        id="renew_token",
        name="Renew Kite access_token (TOTP)",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    _scheduler.add_job(
        job_daily_brief,
        CronTrigger(day_of_week="mon-fri", hour=7, minute=0, timezone=_IST),
        id="daily_brief",
        name="Pre-market Daily Brief (AI Research)",
        replace_existing=True,
        misfire_grace_time=1800,
    )

    _scheduler.add_job(
        job_morning_pipeline,
        CronTrigger(hour=9, minute=15, timezone=_IST),
        id="morning_pipeline",
        name="Morning pipeline: ingestion + gatekeeper",
        replace_existing=True,
        misfire_grace_time=1800,
    )
    _scheduler.add_job(
        job_eod_pipeline,
        CronTrigger(hour=16, minute=0, timezone=_IST),
        id="eod_pipeline",
        name="EOD pipeline: gatekeeper + SSE broadcast",
        replace_existing=True,
        misfire_grace_time=1800,
    )
    _scheduler.add_job(
        job_macro_pipeline,
        CronTrigger(hour=16, minute=2, timezone=_IST),
        id="macro_pipeline",
        name="Macro: sector scoring pipeline",
        replace_existing=True,
        misfire_grace_time=1800,
    )
    _scheduler.add_job(
        job_strategy_e_pipeline,
        CronTrigger(hour=16, minute=5, timezone=_IST),
        id="strategy_e_pipeline",
        name="Strategy E: signal engine + paper tracker",
        replace_existing=True,
        misfire_grace_time=1800,
    )
    _scheduler.add_job(
        job_conviction_pipeline,
        CronTrigger(hour=16, minute=10, timezone=_IST),
        id="conviction_pipeline",
        name="Conviction: cross-strategy signal aggregation",
        replace_existing=True,
        misfire_grace_time=1800,
    )
    _scheduler.add_job(
        job_brahma_pipeline,
        CronTrigger(hour=18, minute=0, timezone=_IST),
        id="brahma_pipeline",
        name="Brahma-AI: scrape → extract → score → alert",
        replace_existing=True,
        misfire_grace_time=1800,
    )
    _scheduler.add_job(
        job_coint_health_check,
        CronTrigger(day_of_week="sun", hour=20, minute=0, timezone=_IST),
        id="coint_health_check",
        name="Weekly cointegration health re-check (EG test on deployed pairs)",
        replace_existing=True,
        misfire_grace_time=3600,
    )

    _scheduler.add_listener(_job_listener, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    _scheduler.start()
    log.info(
        "[SCHEDULER] Started — jobs: renew_token@06:00, morning_pipeline@09:15, "
        "eod_pipeline@16:00, macro_pipeline@16:02, strategy_e_pipeline@16:05, "
        "conviction_pipeline@16:10, brahma_pipeline@18:00, "
        "coint_health_check@Sun20:00 (all IST)"
    )
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        log.info("[SCHEDULER] Stopped")


# ---------------------------------------------------------------------------
# Standalone runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import os
    import sys

    sys.path.insert(0, os.path.dirname(__file__))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
    )

    sched = start_scheduler()
    log.info("Scheduler running. Ctrl-C to stop.")
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        stop_scheduler()
