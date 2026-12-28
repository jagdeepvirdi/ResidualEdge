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


def job_fm_gate_check() -> None:
    """Sun 20:00 IST — weekly FM gate re-evaluation alongside cointegration health check.
    Runs the V0 vs V4 backtest gate and writes gate_result.json.
    """
    log.info("[SCHEDULER] job_fm_gate_check: starting")
    try:
        from strategy_e.fm_backtest_gate import run_gate

        passed = run_gate()
        log.info("[SCHEDULER] job_fm_gate_check: gate %s", "PASS" if passed else "FAIL")
    except Exception as exc:
        log.error("[SCHEDULER] job_fm_gate_check: FAILED — %s", exc)


def job_portfolio_nav_snapshot() -> None:
    """16:15 IST (Mon-Fri) — Record daily NAV snapshot for Strategy B equity curve."""
    log.info("[SCHEDULER] job_portfolio_nav_snapshot: starting")
    try:
        from routes.portfolio import record_nav_snapshot

        row = record_nav_snapshot()
        log.info("[SCHEDULER] job_portfolio_nav_snapshot: done — %s", row)
    except Exception as exc:
        log.error("[SCHEDULER] job_portfolio_nav_snapshot: FAILED — %s", exc)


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


def job_corporate_action_normalizer() -> None:
    """07:30 IST (daily) — backward-adjust prices for all symbols after overnight data load."""
    log.info("[SCHEDULER] job_corporate_action_normalizer: starting")
    try:
        from publisher import publish_event
        from normalizer.corporate_actions import compute_adjusted_prices

        publish_event(
            "Corp Action Normalizer",
            "running",
            message="Computing backward-adjusted prices",
        )
        n = compute_adjusted_prices()
        publish_event(
            "Corp Action Normalizer",
            "done",
            rows_processed=n,
            message=f"{n} adjusted price rows written",
        )
        log.info("[SCHEDULER] job_corporate_action_normalizer: %d rows", n)
    except Exception as exc:
        log.error("[SCHEDULER] job_corporate_action_normalizer: FAILED — %s", exc)
        _try_publish_error("Corp Action Normalizer", exc)


def job_strategy_b_rebalance() -> None:
    """Last Friday of month 16:30 IST — compute Strategy B monthly rebalance plan."""
    log.info("[SCHEDULER] job_strategy_b_rebalance: starting")
    try:
        import json
        from pathlib import Path
        from publisher import publish_event

        publish_event(
            "Strategy B · Rebalance",
            "running",
            message="Monthly rebalance scoring started",
        )

        from strategy_b.features import extract_features
        from strategy_b.scorer import score_stocks
        from strategy_b.rebalancer import rebalance

        features = extract_features()
        if not features:
            publish_event(
                "Strategy B · Rebalance", "error", message="No feature data available"
            )
            log.warning("[SCHEDULER] job_strategy_b_rebalance: no feature data")
            return

        scored = score_stocks(features)
        new_holdings = rebalance(scored)

        # Load current holdings for diff
        holdings_path = Path("data/portfolios/holdings_b.json")
        current_symbols: set[str] = set()
        if holdings_path.exists():
            with open(holdings_path, "r", encoding="utf-8") as f:
                current = json.load(f)
            current_symbols = {h.get("tkr", "") for h in current if h.get("tkr")}

        new_symbols = {h.symbol for h in new_holdings}
        to_buy = sorted(new_symbols - current_symbols)
        to_sell = sorted(current_symbols - new_symbols)
        to_resize = sorted(new_symbols & current_symbols)

        plan = {
            "computed_at": datetime.now().isoformat(),
            "to_buy": to_buy,
            "to_sell": to_sell,
            "to_resize": to_resize,
            "new_allocation": [
                {
                    "symbol": h.symbol,
                    "weight_pct": round(h.weight * 100, 2),
                    "notional_rs": round(h.notional, 2),
                    "kelly_f": round(h.kelly_fraction, 4),
                }
                for h in new_holdings
            ],
        }

        plan_path = Path("data/portfolios/rebalance_plan_b.json")
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, indent=2)

        msg = (
            f"Plan ready: {len(to_buy)} new, "
            f"{len(to_sell)} exit, {len(to_resize)} resize"
        )
        publish_event(
            "Strategy B · Rebalance",
            "done",
            rows_processed=len(new_holdings),
            message=msg,
        )

        try:
            from notifier import send_message

            from execution import halt

            lines = ["📊 <b>Strategy B Monthly Rebalance Plan</b>"]
            if halt.is_halted():
                lines.append("⛔ <b>TRADING IS HALTED. Do not act on this plan.</b>")
            if to_buy:
                lines.append(f"🟢 Buy ({len(to_buy)}): {', '.join(to_buy[:10])}")
            if to_sell:
                lines.append(f"🔴 Exit ({len(to_sell)}): {', '.join(to_sell[:10])}")
            if to_resize:
                lines.append(
                    f"🔄 Resize ({len(to_resize)}): {', '.join(to_resize[:10])}"
                )
            lines.append("Plan saved → data/portfolios/rebalance_plan_b.json")
            send_message("\n".join(lines))
        except Exception:
            pass

        log.info("[SCHEDULER] job_strategy_b_rebalance: %s", msg)

    except Exception as exc:
        log.error("[SCHEDULER] job_strategy_b_rebalance: FAILED — %s", exc)
        _try_publish_error("Strategy B · Rebalance", exc)


def job_intraday_circuit_breaker() -> None:
    """Every 30 min 09:00–15:30 IST (Mon-Fri) — auto-halt if portfolio P&L < threshold."""
    log.info("[SCHEDULER] job_intraday_circuit_breaker: checking portfolio P&L")
    try:
        import json
        from publisher import publish_event
        from risk.gatekeeper import check_intraday_circuit_breaker

        holdings, holdings_error = _load_holdings_b()
        if holdings_error:
            message = f"Circuit breaker NOT run. {holdings_error}"
            log.warning("job_intraday_circuit_breaker: %s", message)
            publish_event("Intraday P&L Check", "error", message=message)
            return

        should_halt, reason, pnl_pct = check_intraday_circuit_breaker(holdings)

        publish_event(
            "Intraday P&L Check",
            "error" if should_halt else "done",
            message=(
                f"P&L: {pnl_pct:+.2f}%"
                + (f" — AUTO-HALT: {reason}" if should_halt else "")
            ),
        )

        if should_halt:
            from execution.halt import AUTO_HALT_PATH as halt_path

            halt_path.parent.mkdir(parents=True, exist_ok=True)
            with open(halt_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "armed": True,
                        "reason": reason,
                        "triggered_at": datetime.now().isoformat(),
                    },
                    f,
                )

            log.error("[SCHEDULER] AUTO-HALT triggered — %s", reason)
            _run_and_broadcast_gatekeeper()

            try:
                from notifier import send_message

                send_message(
                    f"🚨 <b>AUTO-HALT TRIGGERED</b>\n{reason}\n"
                    "Kill switch armed. Manual intervention required to resume."
                )
            except Exception:
                pass

    except Exception as exc:
        log.error("[SCHEDULER] job_intraday_circuit_breaker: FAILED — %s", exc)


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


def _load_holdings_b() -> tuple[list[dict], str]:
    """Read the live Strategy B holdings file.

    Returns:
        (holdings, error). error is empty on success; otherwise it says why the
        risk checks have nothing to check.
    """
    import json
    from pathlib import Path

    path = Path("data/portfolios/holdings_b.json")
    if not path.exists():
        return [], f"Strategy B holdings file not found: {path.resolve()}"
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        return [], f"Strategy B holdings file unreadable: {path.resolve()} ({exc})"
    if not isinstance(data, list) or not all(isinstance(h, dict) for h in data):
        return (
            [],
            f"Strategy B holdings file is not a list of holdings: {path.resolve()}",
        )
    if not any(h.get("tkr") for h in data):
        return [], f"Strategy B holdings file has no tickers: {path.resolve()}"
    return data, ""


def _run_and_broadcast_gatekeeper() -> None:
    """Run gatekeeper over Strategy B holdings and POST results to SSE.

    Also computes portfolio VaR and includes any active auto-halt state in the broadcast.
    """
    import html
    import json

    from notifier import send_message
    from publisher import publish_event
    from risk.gatekeeper import (
        run_gatekeeper,
        compute_portfolio_var,
        check_sector_concentration,
    )
    from publisher import publish_gatekeeper_state

    # Only ever check real holdings: a substitute list would look like a passing
    # risk check while live capital goes unchecked.
    holdings, holdings_error = _load_holdings_b()
    symbols = [h["tkr"] for h in holdings if h.get("tkr")]

    if holdings_error:
        message = f"Risk checks NOT run. {holdings_error}"
        log.error("_run_and_broadcast_gatekeeper: %s", message)
        publish_event("Risk Gatekeeper", "error", message=message)
        send_message(f"⚠️ <b>RISK GATEKEEPER</b>\n{html.escape(message)}")
        results = []
    else:
        log.info("_run_and_broadcast_gatekeeper: checking %d holdings", len(symbols))
        results = run_gatekeeper(symbols)

    # Portfolio VaR (historical simulation, 1-day 95%)
    var_95_1d = 0.0
    if holdings:
        try:
            var_95_1d = compute_portfolio_var(holdings)
            log.info("_run_and_broadcast_gatekeeper: VaR 95%% 1d = ₹%.0f", var_95_1d)
        except Exception as exc:
            log.warning(
                "_run_and_broadcast_gatekeeper: VaR failed (non-fatal) — %s", exc
            )

    # Check persisted auto-halt state (written by circuit breaker job)
    auto_halt = False
    auto_halt_reason = ""
    from execution.halt import AUTO_HALT_PATH as halt_path

    if halt_path.exists():
        try:
            with open(halt_path, "r", encoding="utf-8") as f:
                halt_data = json.load(f)
            auto_halt = bool(halt_data.get("armed", False))
            auto_halt_reason = str(halt_data.get("reason", ""))
        except Exception:
            pass

    # Sector concentration check (ACTION-038)
    sector_conc: list[dict] = []
    if holdings:
        try:
            sector_conc = check_sector_concentration(holdings)
        except Exception as exc:
            log.warning(
                "_run_and_broadcast_gatekeeper: sector concentration failed — %s", exc
            )

    publish_gatekeeper_state(
        results,
        var_95_1d=var_95_1d,
        auto_halt=auto_halt,
        auto_halt_reason=auto_halt_reason,
        sector_concentration=sector_conc,
        holdings_error=holdings_error,
    )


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
        job_corporate_action_normalizer,
        CronTrigger(hour=7, minute=30, timezone=_IST),
        id="corp_action_normalizer",
        name="Corporate action normalizer: backward-adjust prices",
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
        job_intraday_circuit_breaker,
        CronTrigger(day_of_week="mon-fri", hour="9-15", minute="*/30", timezone=_IST),
        id="intraday_circuit_breaker",
        name="Intraday P&L circuit breaker (auto-halt at threshold)",
        replace_existing=True,
        misfire_grace_time=600,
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
        job_strategy_b_rebalance,
        CronTrigger(
            month="*", day="25-31", day_of_week="fri", hour=16, minute=30, timezone=_IST
        ),
        id="strategy_b_rebalance",
        name="Strategy B: monthly rebalance plan (last Friday of month)",
        replace_existing=True,
        misfire_grace_time=3600,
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
        job_portfolio_nav_snapshot,
        CronTrigger(day_of_week="mon-fri", hour=16, minute=15, timezone=_IST),
        id="portfolio_nav_snapshot",
        name="Portfolio NAV snapshot: daily Strategy B equity curve datapoint",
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
    _scheduler.add_job(
        job_fm_gate_check,
        CronTrigger(day_of_week="sun", hour=20, minute=5, timezone=_IST),
        id="fm_gate_check",
        name="Weekly FM gate: V0 vs V4 backtest gate re-evaluation",
        replace_existing=True,
        misfire_grace_time=3600,
    )

    _scheduler.add_listener(_job_listener, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    _scheduler.start()
    log.info(
        "[SCHEDULER] Started — jobs: renew_token@06:00, daily_brief@07:00 (Mon-Fri), "
        "corp_action_normalizer@07:30, morning_pipeline@09:15, "
        "intraday_circuit_breaker@09:00-15:30/30min (Mon-Fri), "
        "eod_pipeline@16:00, strategy_b_rebalance@16:30 (last Fri of month), "
        "macro_pipeline@16:02, strategy_e_pipeline@16:05, "
        "conviction_pipeline@16:10, portfolio_nav_snapshot@16:15 (Mon-Fri), "
        "brahma_pipeline@18:00, coint_health_check@Sun20:00 (all IST)"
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
