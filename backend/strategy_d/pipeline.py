"""
pipeline.py

Main orchestrator for Strategy D (Brahma-AI).
Coordinates announcements scraper, LLM extraction, and quantitative scoring.
Emits SSE pipeline events.
"""
from __future__ import annotations

import logging
from datetime import datetime

from publisher import publish_event
from strategy_d.scraper import download_filings
from strategy_d.extractor import process_and_persist_filings
from strategy_d.scoring import calculate_infrastructure_scores

log = logging.getLogger(__name__)

def run_brahma_pipeline() -> bool:
    """Orchestrates all phases of the Brahma-AI tracking engine."""
    log.info("Brahma-AI Pipeline: Starting extraction and scoring workflow")
    ts = datetime.now().strftime("%H:%M:%S")

    # Stage 1: Ingestion
    publish_event("Brahma Ingestion", "running", message="Scraping BSE/NSE regulatory announcement feeds")
    try:
        filings = download_filings()
        publish_event(
            "Brahma Ingestion",
            "done",
            rows_processed=len(filings),
            message=f"Downloaded/Generated {len(filings)} documents to /data/raw/"
        )
    except Exception as exc:
        log.error("Brahma Ingestion failed: %s", exc)
        publish_event("Brahma Ingestion", "error", message=str(exc))
        return False

    # Stage 2: LLM Extraction
    publish_event("LLM Extraction", "running", message="Processing filings text with LLM parser")
    try:
        persisted_count = process_and_persist_filings(filings)
        publish_event(
            "LLM Extraction",
            "done",
            rows_processed=persisted_count,
            message=f"Extracted and saved {persisted_count} records to DB"
        )
    except Exception as exc:
        log.error("LLM Extraction failed: %s", exc)
        publish_event("LLM Extraction", "error", message=str(exc))
        return False

    # Stage 3: Scoring & Anti-Hype Filtering
    publish_event("Infrastructure Scoring", "running", message="Calculating bottleneck scores & anti-hype risks")
    try:
        scored = calculate_infrastructure_scores()
        publish_event(
            "Infrastructure Scoring",
            "done",
            rows_processed=len(scored),
            message=f"Computed ranking scores for {len(scored)} entries"
        )
    except Exception as exc:
        log.error("Infrastructure Scoring failed: %s", exc)
        publish_event("Infrastructure Scoring", "error", message=str(exc))
        return False

    log.info("Brahma-AI Pipeline: Successfully completed all phases")
    return True

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
    run_brahma_pipeline()
