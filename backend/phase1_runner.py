"""
ResidualEdge — Phase 1 runner.

Executes all four ingestion sub-stages in sequence:
  1. Data Ingestion      (equity universe + OHLCV + corporate actions + macro)
  2. CA Normalizer       (adjusted prices + dividend ledger)
  3. Log-Transform       (log_volume, log_adtv, log_market_cap)
  4. OVB Scanner         (rolling β^s − β^l regressions, flag leakages)

Each stage emits SSE events to the Phase 0 pub-sub server (non-fatal if server is down).

Usage:
    cd backend
    python phase1_runner.py

Required env vars (see .env.example):
    DATABASE_URL   — Postgres (or SQLite fallback for dev)
    SSE_SERVER_URL — Phase 0 SSE server (default http://localhost:8765)
"""
import logging
import sys
import time

import config
from db.connection import init_db
import ingestion.pipeline as ingest_stage
import normalizer.pipeline as normalize_stage
import transforms.pipeline as transform_stage
import ovb_scanner.pipeline as ovb_stage

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
log = logging.getLogger("phase1")


def main() -> None:
    log.info("=== ResidualEdge Phase 1: Data Ingestion Pipeline ===")
    log.info("DB:         %s", config.DATABASE_URL)
    log.info("SSE:        %s", config.SSE_SERVER_URL)
    log.info("Date range: %s → %s", config.DATA_START_DATE, config.DATA_END_DATE or "today")

    t0 = time.perf_counter()

    log.info("Initialising database schema …")
    init_db()

    stages = [
        ("Data Ingestion",  ingest_stage.run),
        ("CA Normalizer",   normalize_stage.run),
        ("Log-Transform",   transform_stage.run),
        ("OVB Scanner",     ovb_stage.run),
    ]

    for name, fn in stages:
        t1 = time.perf_counter()
        log.info("─── Stage: %s ───", name)
        try:
            result = fn()
            log.info("✓ %s done in %.1fs  %s", name, time.perf_counter() - t1, result)
        except Exception as exc:
            log.error("✗ %s FAILED: %s", name, exc)
            sys.exit(1)

    log.info("=== Phase 1 complete in %.1fs ===", time.perf_counter() - t0)


if __name__ == "__main__":
    main()
