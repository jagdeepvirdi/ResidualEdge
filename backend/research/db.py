"""
Daily Brief — AI Research Layer Database Interface.

Handles fetching the research universe of symbols, saving briefs,
retrieving the latest brief, and listing brief histories.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select, desc, insert, and_

from db.connection import get_engine
from db.models import research_briefs, adjusted_prices

log = logging.getLogger(__name__)


def get_universe_symbols() -> list[str]:
    """
    Returns the current research universe:
      - Strategy B latest holdings
      - Strategy E active pair legs
      - Manually configured watchlist from data/config/watchlist.json
    """
    symbols = set()

    # 1. Load Strategy B holdings
    path_b = Path("data/signals/strategy_b_latest.json")
    if path_b.exists():
        try:
            with open(path_b, "r", encoding="utf-8") as f:
                data_b = json.load(f)
                symbols.update(data_b.keys())
        except Exception as exc:
            log.warning("get_universe_symbols: failed to load B holdings: %s", exc)

    # 2. Load Strategy E active pairs legs
    path_e = Path("data/signals/strategy_e_latest.json")
    if path_e.exists():
        try:
            with open(path_e, "r", encoding="utf-8") as f:
                data_e = json.load(f)
                for pair in data_e:
                    if pair.get("symbol_a"):
                        symbols.add(pair["symbol_a"])
                    if pair.get("symbol_b"):
                        symbols.add(pair["symbol_b"])
        except Exception as exc:
            log.warning("get_universe_symbols: failed to load E signals: %s", exc)

    # 3. Load watchlist.json if it exists
    path_w = Path("data/config/watchlist.json")
    if path_w.exists():
        try:
            with open(path_w, "r", encoding="utf-8") as f:
                data_w = json.load(f)
                if isinstance(data_w, list):
                    symbols.update(data_w)
        except Exception as exc:
            log.warning("get_universe_symbols: failed to load watchlist: %s", exc)

    # Fallback if completely empty
    if not symbols:
        import config
        # Use top 15 of Nifty 500
        symbols.update(config.NIFTY_500_UNIVERSE[:15])

    return sorted(list(symbols))


def save_brief(
    symbol: str,
    brief_date: date,
    summary: str,
    bull_case: str,
    bear_case: str,
    risk_flags: list[str] | str,
    thesis_status: str,
    confidence: int,
    sources_used: list[str] | str,
    raw_model_output: str,
) -> None:
    """
    Save or update an AI research brief for a symbol and date.
    """
    # Serialize list inputs to JSON strings
    rf_str = json.dumps(risk_flags) if isinstance(risk_flags, list) else risk_flags
    sources_str = json.dumps(sources_used) if isinstance(sources_used, list) else sources_used

    try:
        from db.upsert import upsert_rows
        engine = get_engine()
        row = {
            "symbol": symbol,
            "brief_date": brief_date,
            "generated_at": datetime.utcnow(),
            "summary": summary,
            "bull_case": bull_case,
            "bear_case": bear_case,
            "risk_flags": rf_str,
            "thesis_status": thesis_status,
            "confidence": confidence,
            "sources_used": sources_str,
            "raw_model_output": raw_model_output,
            "human_rating": "unrated",
        }

        with engine.begin() as conn:
            upsert_rows(
                conn, research_briefs, [row],
                conflict_cols=["symbol", "brief_date"],
                update_cols=[
                    "generated_at", "summary", "bull_case", "bear_case",
                    "risk_flags", "thesis_status", "confidence",
                    "sources_used", "raw_model_output"
                ]
            )
        log.info("Saved research brief for %s on %s", symbol, brief_date)
    except Exception as exc:
        log.error("Failed to save research brief for %s: %s", symbol, exc)
        raise


def get_latest_brief(symbol: str) -> dict[str, Any] | None:
    """
    Fetches the most recent brief for the given symbol.
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            stmt = (
                select(research_briefs)
                .where(research_briefs.c.symbol == symbol)
                .order_by(desc(research_briefs.c.brief_date))
                .limit(1)
            )
            row = conn.execute(stmt).fetchone()

        if row is None:
            return None

        # Return as dict
        return _row_to_dict(row)
    except Exception as exc:
        log.error("Failed to retrieve latest brief for %s: %s", symbol, exc)
        return None


def get_brief_history(symbol: str, n_days: int = 30) -> list[dict[str, Any]]:
    """
    Fetches historical briefs for a symbol up to n_days.
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            stmt = (
                select(research_briefs)
                .where(research_briefs.c.symbol == symbol)
                .order_by(desc(research_briefs.c.brief_date))
                .limit(n_days)
            )
            rows = conn.execute(stmt).fetchall()

        return [_row_to_dict(r) for r in rows]
    except Exception as exc:
        log.error("Failed to retrieve brief history for %s: %s", symbol, exc)
        return []


def get_all_latest_briefs() -> list[dict[str, Any]]:
    """
    Fetches the most recent brief for all symbols in the database.
    """
    try:
        from sqlalchemy import func
        engine = get_engine()
        with engine.connect() as conn:
            # subquery: max brief_date per symbol
            sub = (
                select(
                    research_briefs.c.symbol,
                    func.max(research_briefs.c.brief_date).label("max_date"),
                )
                .group_by(research_briefs.c.symbol)
                .subquery()
            )
            stmt = (
                select(research_briefs)
                .join(
                    sub,
                    (research_briefs.c.symbol == sub.c.symbol)
                    & (research_briefs.c.brief_date == sub.c.max_date)
                )
            )
            rows = conn.execute(stmt).fetchall()
        return [_row_to_dict(r) for r in rows]
    except Exception as exc:
        log.error("Failed to fetch all latest briefs: %s", exc)
        return []


def get_directional_accuracy(min_sample: int = 5) -> dict[str, Any]:
    """
    Compute directional accuracy for 'weakening' and 'broken' thesis calls.

    For each brief where thesis_status is 'weakening' or 'broken', look up the
    adjusted close price on brief_date and the closest available price ~5 trading
    days later.  A correct call is one where the price declined over that window.

    Returns:
        {
            "total": int,           # number of weakening/broken briefs evaluated
            "correct": int,         # those followed by a price decline within 5 days
            "accuracy_pct": float,  # correct / total * 100, or None if total < min_sample
            "min_threshold": 55.0,  # benchmark to beat
            "sufficient_data": bool,
        }
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            # Fetch all weakening/broken briefs that have a brief_date
            bearish_briefs = conn.execute(
                select(
                    research_briefs.c.symbol,
                    research_briefs.c.brief_date,
                ).where(
                    research_briefs.c.thesis_status.in_(["weakening", "broken"])
                )
            ).fetchall()

        if not bearish_briefs:
            return {"total": 0, "correct": 0, "accuracy_pct": None,
                    "min_threshold": 55.0, "sufficient_data": False}

        total = 0
        correct = 0

        with engine.connect() as conn:
            for row in bearish_briefs:
                symbol = row.symbol
                brief_date = row.brief_date

                # Price on brief_date (or nearest prior trading day)
                entry_row = conn.execute(
                    select(adjusted_prices.c.close_adj)
                    .where(
                        and_(
                            adjusted_prices.c.symbol == symbol,
                            adjusted_prices.c.trade_date <= brief_date,
                        )
                    )
                    .order_by(adjusted_prices.c.trade_date.desc())
                    .limit(1)
                ).fetchone()

                if entry_row is None or entry_row.close_adj is None:
                    continue  # no price data for this symbol

                # Price ~5 trading days later: fetch the 5th row after brief_date
                exit_row = conn.execute(
                    select(adjusted_prices.c.close_adj)
                    .where(
                        and_(
                            adjusted_prices.c.symbol == symbol,
                            adjusted_prices.c.trade_date > brief_date,
                        )
                    )
                    .order_by(adjusted_prices.c.trade_date.asc())
                    .offset(4)   # skip rows 0-3, take the 5th trading day
                    .limit(1)
                ).fetchone()

                if exit_row is None or exit_row.close_adj is None:
                    continue  # not enough future data yet

                entry_price = float(entry_row.close_adj)
                exit_price = float(exit_row.close_adj)

                if entry_price <= 0:
                    continue

                total += 1
                if exit_price < entry_price:
                    correct += 1

        sufficient = total >= min_sample
        accuracy = round(correct / total * 100, 1) if total > 0 else None

        return {
            "total": total,
            "correct": correct,
            "accuracy_pct": accuracy,
            "min_threshold": 55.0,
            "sufficient_data": sufficient,
        }

    except Exception as exc:
        log.error("get_directional_accuracy() failed: %s", exc)
        return {"total": 0, "correct": 0, "accuracy_pct": None,
                "min_threshold": 55.0, "sufficient_data": False}


def _row_to_dict(row: Any) -> dict[str, Any]:

    # Helper to clean/parse stored JSON strings back to lists
    try:
        rf = json.loads(row.risk_flags) if row.risk_flags else []
    except Exception:
        rf = row.risk_flags or []

    try:
        sources = json.loads(row.sources_used) if row.sources_used else []
    except Exception:
        sources = row.sources_used or []

    return {
        "id": row.id,
        "symbol": row.symbol,
        "brief_date": str(row.brief_date),
        "generated_at": row.generated_at.isoformat() if row.generated_at else None,
        "summary": row.summary,
        "bull_case": row.bull_case,
        "bear_case": row.bear_case,
        "risk_flags": rf,
        "thesis_status": row.thesis_status,
        "confidence": row.confidence,
        "sources_used": sources,
        "raw_model_output": row.raw_model_output,
        "human_rating": row.human_rating,
    }
