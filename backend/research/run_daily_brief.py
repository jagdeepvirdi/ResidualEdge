"""
Daily Brief — AI Research Layer Runner.

Orchestrates the pre-market research loop:
  - Ingests context bundle for each active ticker.
  - Loads the prior brief for comparison.
  - Feeds data to Claude API to generate a new brief.
  - Saves the brief in the database.
  - Logs audit history in research_brief_runs.

Can be run via cron or manually from the CLI:
    python research/run_daily_brief.py --symbol RELIANCE
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

# Add backend directory to python path
sys.path.insert(0, str(Path(__file__).parent.parent.absolute()))

from db.connection import get_engine
from db.models import research_brief_runs
from publisher import publish_event
from research.db import get_universe_symbols, get_latest_brief, save_brief
from research.ingest import fetch_context_bundle
from research.agent import generate_brief

log = logging.getLogger(__name__)


def run_research_pipeline(symbol_override: str | None = None) -> dict:
    """
    Run the Daily Brief generation pipeline.
    """
    start_time = datetime.now(tz=timezone.utc)
    today = date.today()

    publish_event("Daily Brief Research", "running", message="AI analysis loop started")
    log.info("[RESEARCH PIPELINE] Starting daily brief pipeline for date: %s", today)

    # 1. Resolve universe
    if symbol_override:
        symbols = [symbol_override.upper()]
        log.info("[RESEARCH PIPELINE] Overridden symbols list: %s", symbols)
    else:
        symbols = get_universe_symbols()
        log.info("[RESEARCH PIPELINE] Research universe: %d symbol(s) found", len(symbols))

    processed_count = 0
    failed_count = 0
    errors_log = []

    for sym in symbols:
        try:
            log.info("[RESEARCH PIPELINE] Processing: %s", sym)
            publish_event("Daily Brief Research", "running", message=f"Analyzing {sym}")

            # Context
            context = fetch_context_bundle(sym)

            # Prior brief
            prior = get_latest_brief(sym)

            # Generate new brief
            brief = generate_brief(sym, context, prior)

            # Save in database
            save_brief(
                symbol=sym,
                brief_date=today,
                summary=brief["summary"],
                bull_case=brief["bull_case"],
                bear_case=brief["bear_case"],
                risk_flags=brief["risk_flags"],
                thesis_status=brief["thesis_status"],
                confidence=brief["confidence"],
                sources_used=brief["sources_used"],
                raw_model_output=brief["raw_model_output"],
            )

            processed_count += 1
            log.info("[RESEARCH PIPELINE] Successfully completed %s", sym)

            # Rate limit (1s sleep)
            time.sleep(1.0)

        except Exception as exc:
            failed_count += 1
            err_msg = f"{sym} failed: {exc}"
            log.error("[RESEARCH PIPELINE] %s", err_msg)
            errors_log.append(err_msg)

    end_time = datetime.now(tz=timezone.utc)
    errors_str = "\n".join(errors_log) if errors_log else None
    
    # Simple token estimation: ~2500 tokens per ticker run
    est_tokens = processed_count * 2500

    # 2. Record run in database audit log
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                research_brief_runs.insert().values(
                    run_date=today,
                    start_time=start_time,
                    end_time=end_time,
                    symbols_processed=processed_count,
                    symbols_failed=failed_count,
                    estimated_tokens=est_tokens,
                    errors=errors_str,
                )
            )
        log.info("[RESEARCH PIPELINE] Recorded run in research_brief_runs")
    except Exception as exc:
        log.error("[RESEARCH PIPELINE] Failed to save run audit log: %s", exc)

    # 3. Publish completion event
    status = "done" if failed_count == 0 else "error"
    msg = f"processed={processed_count} failed={failed_count} tokens={est_tokens}"
    if errors_str:
        msg += f" | Errors: {errors_log[0]}"
        
    publish_event("Daily Brief Research", status, rows_processed=processed_count, message=msg)
    log.info("[RESEARCH PIPELINE] Complete: %s", msg)

    return {
        "processed": processed_count,
        "failed": failed_count,
        "tokens": est_tokens,
        "status": status,
    }


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
    )

    parser = argparse.ArgumentParser(description="Residual Edge Daily Brief Research Ingestion Agent")
    parser.add_argument("--symbol", type=str, default=None, help="Process research for a single symbol ticker")
    args = parser.parse_args()

    run_research_pipeline(args.symbol)
