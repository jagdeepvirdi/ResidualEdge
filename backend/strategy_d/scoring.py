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
    pe_defaults = {
        "BHEL": 45.0,
        "ABB": 75.0,
        "SIEMENS": 65.0,
        "TATAPOWER": 30.0,
        "KEC": 25.0,
        "SUZLON": 95.0,
    }
    return pe_defaults.get(symbol.upper(), 25.0)


def _get_company_names(engine) -> dict[str, str]:
    """Bulk-fetch company names from equities table (ACTION-020)."""
    try:
        from db.models import equities

        with engine.connect() as conn:
            rows = conn.execute(select(equities.c.symbol, equities.c.name)).fetchall()
        return {r.symbol: r.name for r in rows if r.name}
    except Exception as exc:
        log.warning("Failed to fetch company names: %s", exc)
        return {}


def _quarterly_key(filing_date: date) -> str:
    """Return 'YYYY-QN' bucket string for a filing date."""
    q = (filing_date.month - 1) // 3 + 1
    return f"{filing_date.year}-Q{q}"


def calculate_infrastructure_scores() -> list[dict]:
    """
    Recalculates Bottleneck Scores and flags hype traps.
    Updates DB and writes signals JSON.
    """
    log.info("Calculating Brahma-AI Infrastructure Scores...")
    engine = get_engine()

    # Bulk fetch company names (ACTION-020)
    company_names = _get_company_names(engine)

    # 1. Fetch all extractions
    with engine.connect() as conn:
        stmt = select(brahma_extractions).order_by(
            brahma_extractions.c.filing_date.desc()
        )
        rows = conn.execute(stmt).fetchall()

    if not rows:
        log.warning("No extractions found to score.")
        return []

    scored_records = []

    # Group rows by symbol, sort chronologically
    by_symbol: dict[str, list] = {}
    for r in rows:
        by_symbol.setdefault(r.symbol, []).append(r)

    for symbol, sym_rows in by_symbol.items():
        sym_rows.sort(key=lambda x: x.filing_date)

        # Build quarterly score history for this symbol (ACTION-022)
        quarterly_scores: dict[str, float] = {}

        for idx, r in enumerate(sym_rows):
            current_ob = float(r.order_book_cr or 0.0)
            prior_ob = 0.0
            prior_datacenter = False
            prior_infra_score = 0.0
            if idx > 0:
                prior_ob = float(sym_rows[idx - 1].order_book_cr or 0.0)
                prior_datacenter = bool(sym_rows[idx - 1].datacenter_exposure)
                prior_infra_score = float(
                    getattr(sym_rows[idx - 1], "infrastructure_score", None) or 0.0
                )

            ob_growth = (
                (current_ob / prior_ob)
                if prior_ob > 0.0
                else (1.15 if current_ob > 0.0 else 1.0)
            )

            capacity_mw = int(r.capacity_mw_announced or 0)
            commissioned_mw = int(
                getattr(r, "capacity_mw_commissioned", None) or 0
            )  # ACTION-021
            capex_allocation = max(50.0, float(capacity_mw * 5.0))

            pe = get_pe_ratio(symbol)
            infra_score = (
                round((ob_growth * capex_allocation) / pe * 10, 2) if pe > 0.0 else 0.0
            )

            text_lower = (r.text_evidence or "").lower()
            ai_mentions = (
                text_lower.count("ai")
                + text_lower.count("intelligence")
                + text_lower.count("machine learning")
            )
            hype_risk = pe > 80.0 and capacity_mw == 0 and ai_mentions >= 1

            try:
                with engine.begin() as conn:
                    conn.execute(
                        update(brahma_extractions)
                        .where(brahma_extractions.c.id == r.id)
                        .values(infrastructure_score=infra_score, hype_risk=hype_risk)
                    )
            except Exception as exc:
                log.error("Failed to update score for extraction id=%d: %s", r.id, exc)

            # Alerts: order book / DC exposure / score threshold (ACTION-028)
            if idx > 0:
                _fire_brahma_alerts(
                    symbol,
                    current_ob,
                    prior_ob,
                    bool(r.datacenter_exposure),
                    prior_datacenter,
                )
                if infra_score >= 70.0 and prior_infra_score < 70.0:
                    _fire_brahma_score_alert(
                        symbol,
                        infra_score,
                        "High Conviction Threshold",
                        f"Infrastructure Score reached {infra_score:.1f} (≥70 threshold)",
                    )
                elif infra_score < 20.0 and prior_infra_score >= 20.0:
                    _fire_brahma_score_alert(
                        symbol,
                        infra_score,
                        "Score Below Floor",
                        f"Infrastructure Score fell to {infra_score:.1f} (<20 floor)",
                    )

            # Track quarterly scores for sparkline (ACTION-022)
            qkey = _quarterly_key(r.filing_date)
            quarterly_scores[qkey] = infra_score

            scored_records.append(
                {
                    "symbol": symbol,
                    "name": company_names.get(
                        symbol, f"{symbol} Infrastructure"
                    ),  # ACTION-020
                    "filing_date": str(r.filing_date),
                    "filing_name": r.filing_name,
                    "datacenter_exposure": bool(r.datacenter_exposure),
                    "capacity_mw_announced": capacity_mw,
                    "capacity_mw_commissioned": commissioned_mw,  # ACTION-021
                    "order_book_cr": current_ob,
                    "bottleneck_category": r.bottleneck_category or "None",
                    "confidence_score": float(r.confidence_score or 0.0),
                    "pe_ratio": pe,
                    "infrastructure_score": infra_score,
                    "hype_risk": hype_risk,
                    "text_evidence": r.text_evidence or "",
                    "_quarterly_scores": quarterly_scores,  # attached for post-processing
                }
            )

    # Write signals JSON
    SIGNALS_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        latest_records: dict[str, dict] = {}
        for rec in sorted(scored_records, key=lambda x: x["filing_date"], reverse=True):
            sym = rec["symbol"]
            if sym not in latest_records:
                latest_records[sym] = rec

        # Build 4-quarter sparkline history per symbol (ACTION-022)
        for rec in latest_records.values():
            qscores = rec.pop("_quarterly_scores", {})
            sorted_quarters = sorted(qscores.keys())[-4:]
            rec["score_history"] = [qscores[q] for q in sorted_quarters]
        # Strip internal key from non-latest records too
        for rec in scored_records:
            rec.pop("_quarterly_scores", None)

        import config as _cfg

        telegram_configured = bool(
            getattr(_cfg, "TELEGRAM_BOT_TOKEN", "")
            and getattr(_cfg, "TELEGRAM_CHAT_ID", "")
        )

        output_data = {
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "telegram_configured": telegram_configured,
            "leaderboard": sorted(
                list(latest_records.values()),
                key=lambda x: x["infrastructure_score"],
                reverse=True,
            ),
        }

        with open(SIGNALS_PATH, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2)
        log.info("Saved latest scored leaderboard to %s", SIGNALS_PATH)
    except Exception as exc:
        log.error("Failed to save brahma_latest JSON: %s", exc)

    return scored_records


def _fire_brahma_score_alert(
    symbol: str, score: float, alert_type: str, detail: str
) -> None:
    """Fire Telegram alert when Infrastructure Score crosses a key threshold (ACTION-028)."""
    try:
        from notifier import notify_brahma_alert

        notify_brahma_alert(symbol=symbol, alert_type=alert_type, detail=detail)
    except Exception as exc:
        log.warning("Brahma score alert skipped (non-fatal): %s", exc)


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
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s"
    )
    calculate_infrastructure_scores()
