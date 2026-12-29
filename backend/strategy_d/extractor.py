"""
extractor.py

Processes raw text announcements into structured metrics.
Uses Claude API JSON mode if ANTHROPIC_API_KEY is configured;
otherwise falls back to an intelligent regex/keyword-based parsing system.
Saves results to the brahma_extractions table.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Any

import httpx

import config
from db.connection import get_engine
from db.models import brahma_extractions

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are Brahma-AI, a quantitative analyst specializing in Indian AI Infrastructure value chain tracking.
Analyze the provided corporate announcement text and extract key metrics.
You MUST output a single, valid JSON object and nothing else.

Schema:
{
  "datacenter_exposure": true, // Boolean: True if explicitly serving data centers/hyperscalers/transformers/AI cooling
  "capacity_mw_announced": 120, // Integer: Megawatts of power/transformer capacity ANNOUNCED or contracted (0 if None)
  "capacity_mw_commissioned": 80, // Integer: Megawatts ALREADY commissioned/energised/operational (0 if None; always ≤ announced)
  "order_book_cr": 450.0, // Float: Total order backlog value in INR Crores (0 if None)
  "bottleneck_category": "Power", // Enum: Power | Transmission | Cooling | Land | None
  "confidence_score": 0.9, // Float: 0.0 to 1.0 based on text clarity
  "text_evidence": "winning a major order worth INR 450 Crores... for power transformers" // Exact text snippet
}
"""


def clean_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def extract_via_claude(text: str) -> dict[str, Any] | None:
    """Calls Claude API to extract structured fields from text."""
    if not config.ANTHROPIC_API_KEY:
        return None

    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": config.ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": "claude-3-5-sonnet-20241022",
        "max_tokens": 1000,
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": f"Extract metrics from this document:\n\n{text}",
            }
        ],
        "temperature": 0.0,
    }

    try:
        res = httpx.post(url, headers=headers, json=payload, timeout=20.0)
        if res.status_code != 200:
            log.error("Claude API error: %d: %s", res.status_code, res.text)
            return None

        content = res.json()["content"][0]["text"]
        cleaned = clean_json(content)
        return json.loads(cleaned)
    except Exception as exc:
        log.error("Failed to communicate with Claude: %s", exc)
        return None


def extract_via_regex(text: str) -> dict[str, Any]:
    """Smart local fallback parser using keyword matching and regular expressions."""
    # 1. Datacenter exposure
    text_lower = text.lower()
    dc_keywords = [
        "data center",
        "datacenter",
        "hyperscaler",
        "cooling",
        "transformer",
        "substation",
        "grid",
        "power supply",
    ]
    dc_exposure = any(kw in text_lower for kw in dc_keywords)

    # 2. Capacity in MW (announced)
    mw_match = re.search(r"(\d+)\s*(?:mw|megawatt)", text_lower)
    capacity = int(mw_match.group(1)) if mw_match else 0

    # 2b. Commissioned MW — look for "commissioned", "energised", "operational" + MW
    commissioned = 0
    comm_match = re.search(
        r"(?:commissioned|energis(?:ed|ed)|operational|synchronized)\D{0,30}(\d+)\s*(?:mw|megawatt)",
        text_lower,
    )
    if not comm_match:
        comm_match = re.search(
            r"(\d+)\s*(?:mw|megawatt)\D{0,30}(?:commissioned|energis(?:ed|ed)|operational)",
            text_lower,
        )
    if comm_match:
        commissioned = min(
            int(comm_match.group(1)), capacity if capacity > 0 else 999999
        )

    # 3. Order Book in INR Crores
    cr_match = re.search(r"(?:inr|rs\.?)\s*([\d,]+)\s*(?:cr|crore)", text_lower)
    order_book = 0.0
    if cr_match:
        try:
            order_book = float(cr_match.group(1).replace(",", ""))
        except ValueError:
            pass

    # 4. Bottleneck category
    category = "None"
    if dc_exposure:
        if any(kw in text_lower for kw in ["cooling", "chiller", "hvac"]):
            category = "Cooling"
        elif any(
            kw in text_lower for kw in ["grid", "transmission", "substation", "line"]
        ):
            category = "Transmission"
        elif any(
            kw in text_lower for kw in ["power", "generation", "solar", "transformer"]
        ):
            category = "Power"
        elif any(
            kw in text_lower
            for kw in ["real estate", "land", "park", "industrial land"]
        ):
            category = "Land"

    # 5. Text evidence (extract sentence containing primary metrics)
    evidence = text
    sentences = text.split(".")
    for s in sentences:
        if any(
            kw in s.lower() for kw in ["crore", "cr", "mw", "data center", "substation"]
        ):
            evidence = s.strip()
            break

    return {
        "datacenter_exposure": dc_exposure,
        "capacity_mw_announced": capacity,
        "capacity_mw_commissioned": commissioned,
        "order_book_cr": order_book,
        "bottleneck_category": category,
        "confidence_score": 0.85 if dc_exposure else 0.5,
        "text_evidence": evidence[:300],
    }


def process_and_persist_filings(filings: list[dict]) -> int:
    """Orchestrates structured LLM extraction and persists results to the database."""
    log.info("Starting Brahma-AI LLM Extraction Engine...")
    engine = get_engine()

    success_count = 0

    for f in filings:
        symbol = f["symbol"]
        f_date = f["filing_date"]
        f_name = f["filing_name"]
        text = f["text"]

        log.info("Processing filing %s for %s", f_name, symbol)

        # Extract structured data
        metrics = extract_via_claude(text)
        if metrics is None:
            log.info(
                "Anthropic API key absent or failed. Running regex fallback parser."
            )
            metrics = extract_via_regex(text)

        # Parse inputs
        dc_exposure = bool(metrics.get("datacenter_exposure", False))
        capacity = int(metrics.get("capacity_mw_announced", 0))
        commissioned = int(metrics.get("capacity_mw_commissioned", 0))
        order_book = float(metrics.get("order_book_cr", 0.0))
        category = str(metrics.get("bottleneck_category", "None"))
        conf = float(metrics.get("confidence_score", 0.0))
        evidence = str(metrics.get("text_evidence", ""))

        row = {
            "symbol": symbol.upper(),
            "filing_date": f_date,
            "filing_name": f_name,
            "datacenter_exposure": dc_exposure,
            "capacity_mw_announced": capacity,
            "capacity_mw_commissioned": commissioned,
            "order_book_cr": order_book,
            "bottleneck_category": category,
            "confidence_score": conf,
            "text_evidence": evidence,
            "extracted_at": datetime.utcnow(),
        }

        try:
            from db.upsert import upsert_rows

            with engine.begin() as conn:
                upsert_rows(
                    conn,
                    brahma_extractions,
                    [row],
                    conflict_cols=["symbol", "filing_date", "filing_name"],
                    update_cols=[
                        "datacenter_exposure",
                        "capacity_mw_announced",
                        "capacity_mw_commissioned",
                        "order_book_cr",
                        "bottleneck_category",
                        "confidence_score",
                        "text_evidence",
                        "extracted_at",
                    ],
                )
            success_count += 1
            log.info("Persisted extraction record for %s on %s", symbol, f_date)
        except Exception as exc:
            log.error("Failed to persist extraction for %s: %s", symbol, exc)

    return success_count


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s"
    )
    # Quick test
    from strategy_d.scraper import download_filings

    filings = download_filings()
    process_and_persist_filings(filings)
