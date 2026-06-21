"""
scoring.py

Calculates the quantitative Infrastructure Score and checks for Software Hype Trap flags.
Updates the database and exports data/signals/brahma_latest.json.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import select, update

from db.connection import get_engine
from db.models import brahma_extractions, fundamentals

log = logging.getLogger(__name__)

SIGNALS_PATH = Path("data/signals/brahma_latest.json")

def get_pe_ratio(symbol: str) -> float:
    """Fetch the trailing P/E ratio from fundamentals database table, defaulting to 25.0 if absent."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            stmt = (
                select(fundamentals.c.pe_ratio)
                .where(fundamentals.c.symbol == symbol.upper())
                .order_by(fundamentals.c.trade_date.desc())
                .limit(1)
            )
            row = conn.execute(stmt).fetchone()
            if row and row.pe_ratio and float(row.pe_ratio) > 0.0:
                return float(row.pe_ratio)
    except Exception as exc:
        log.warning("Failed to fetch P/E ratio for %s: %s", symbol, exc)
    
    # Static defaults if missing from DB (matching standard market multiples)
    pe_defaults = {"BHEL": 45.0, "ABB": 75.0, "SIEMENS": 65.0, "TATAPOWER": 30.0, "KEC": 25.0, "SUZLON": 95.0}
    return pe_defaults.get(symbol.upper(), 25.0)

def calculate_infrastructure_scores() -> list[dict]:
    """
    Recalculates Bottleneck Scores and flags hype traps.
    Updates DB and writes signals JSON.
    """
    log.info("Calculating Brahma-AI Infrastructure Scores...")
    engine = get_engine()
    
    # 1. Fetch all extractions
    with engine.connect() as conn:
        stmt = select(brahma_extractions).order_by(brahma_extractions.c.filing_date.desc())
        rows = conn.execute(stmt).fetchall()
        
    if not rows:
        log.warning("No extractions found to score.")
        return []

    scored_records = []
    
    # Index to find prior filings for YoY order book growth
    # Group rows by symbol
    by_symbol: dict[str, list] = {}
    for r in rows:
        sym = r.symbol
        if sym not in by_symbol:
            by_symbol[sym] = []
        by_symbol[sym].append(r)
        
    for symbol, sym_rows in by_symbol.items():
        # Sort chronological (oldest first)
        sym_rows.sort(key=lambda x: x.filing_date)
        
        for idx, r in enumerate(sym_rows):
            # Calculate YoY Order Book Growth
            current_ob = float(r.order_book_cr or 0.0)
            prior_ob = 0.0
            prior_datacenter = False
            if idx > 0:
                prior_ob = float(sym_rows[idx-1].order_book_cr or 0.0)
                prior_datacenter = bool(sym_rows[idx-1].datacenter_exposure)
                
            if prior_ob > 0.0:
                ob_growth = current_ob / prior_ob
            else:
                # Default growth proxy (1.15 to reflect standard growth if no history)
                ob_growth = 1.15 if current_ob > 0.0 else 1.0

            # Capex Allocation estimate (based on capacity in MW and mentions)
            capacity_mw = int(r.capacity_mw_announced or 0)
            # Allocation score: proxy capex in INR Crores. Let's assume ₹5 Cr per MW if capex not explicitly stated,
            # or use order book share.
            capex_allocation = max(50.0, float(capacity_mw * 5.0))
            
            # Fetch Trailing P/E ratio
            pe = get_pe_ratio(symbol)
            
            # Calculate Score: (ob_growth * capex_allocation) / pe
            if pe > 0.0:
                infra_score = (ob_growth * capex_allocation) / pe
            else:
                infra_score = 0.0
                
            # Scale score for visual presentation (multiply by 10)
            infra_score = round(infra_score * 10, 2)
            
            # Check Hype Risk (Software Trap)
            # If P/E > 80, physical capex = 0 (MW = 0), and text mentions AI heavily.
            # In our mock scraper, Suzlon mentions wind energy AI but has zero capex and PE=95
            hype_risk = False
            text_lower = (r.text_evidence or "").lower()
            ai_mentions = text_lower.count("ai") + text_lower.count("intelligence") + text_lower.count("machine learning")
            if pe > 80.0 and capacity_mw == 0 and ai_mentions >= 1:
                hype_risk = True
                
            # Update Database
            try:
                with engine.begin() as conn:
                    conn.execute(
                        update(brahma_extractions)
                        .where(brahma_extractions.c.id == r.id)
                        .values(infrastructure_score=infra_score, hype_risk=hype_risk)
                    )
            except Exception as exc:
                log.error("Failed to update score for extraction id=%d: %s", r.id, exc)

            # Brahma-AI alerts: fire when signals cross key thresholds vs prior filing
            if idx > 0:
                _fire_brahma_alerts(symbol, current_ob, prior_ob, bool(r.datacenter_exposure), prior_datacenter)

            scored_records.append({
                "symbol": symbol,
                "filing_date": str(r.filing_date),
                "filing_name": r.filing_name,
                "datacenter_exposure": bool(r.datacenter_exposure),
                "capacity_mw_announced": capacity_mw,
                "order_book_cr": current_ob,
                "bottleneck_category": r.bottleneck_category or "None",
                "confidence_score": float(r.confidence_score or 0.0),
                "pe_ratio": pe,
                "infrastructure_score": infra_score,
                "hype_risk": hype_risk,
                "text_evidence": r.text_evidence or ""
            })

    # Write signals JSON
    SIGNALS_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        # Save only the latest record per symbol for the main leaderboard
        latest_records = {}
        for rec in sorted(scored_records, key=lambda x: x["filing_date"], reverse=True):
            sym = rec["symbol"]
            if sym not in latest_records:
                latest_records[sym] = rec
                
        output_data = {
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "leaderboard": sorted(list(latest_records.values()), key=lambda x: x["infrastructure_score"], reverse=True)
        }
        
        with open(SIGNALS_PATH, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2)
        log.info("Saved latest scored leaderboard to %s", SIGNALS_PATH)
    except Exception as exc:
        log.error("Failed to save brahma_latest JSON: %s", exc)

    return scored_records

def _fire_brahma_alerts(
    symbol: str,
    current_ob: float,
    prior_ob: float,
    current_dc: bool,
    prior_dc: bool,
) -> None:
    """Fire Telegram alerts on material changes between consecutive filings."""
    try:
        from notifier import notify_brahma_alert

        if prior_ob > 0 and current_ob / prior_ob > 1.30:
            growth_pct = (current_ob / prior_ob - 1) * 100
            notify_brahma_alert(
                symbol=symbol,
                alert_type="Order Book Growth",
                detail=f"order_book_cr grew +{growth_pct:.0f}% (₹{prior_ob:.0f}Cr → ₹{current_ob:.0f}Cr)",
            )

        if current_dc and not prior_dc:
            notify_brahma_alert(
                symbol=symbol,
                alert_type="Datacenter Exposure Flip",
                detail="datacenter_exposure changed False → True in latest filing",
            )
    except Exception as exc:
        log.warning("Brahma alert skipped (non-fatal): %s", exc)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
    calculate_infrastructure_scores()
