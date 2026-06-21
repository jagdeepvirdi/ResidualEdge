"""
NAV backfill: reconstruct missing Strategy B equity-curve data points on startup.

Gap filling strategy:
  1. Load data/portfolios/nav_history.json
  2. Detect missing calendar dates since inception (adjusted_prices only stores trading days,
     so a query returning empty on a date means it was a weekend/holiday — skip it)
  3. For each missing trading date, sum(qty × close_adj) + idle_cash from adjusted_prices
  4. Persist the merged, gap-filled series back to JSON

Called once at server startup, not on a recurring schedule.
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import TypedDict

from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import adjusted_prices as adj_prices_table

log = logging.getLogger(__name__)

NAV_PATH = Path("data/portfolios/nav_history.json")


class NavPoint(TypedDict):
    date: str
    nav: float


# ---------------------------------------------------------------------------
# I/O helpers
# ---------------------------------------------------------------------------

def _load_nav_history() -> list[NavPoint]:
    if not NAV_PATH.exists():
        return []
    try:
        data = json.loads(NAV_PATH.read_text(encoding="utf-8"))
        return data.get("nav", [])
    except (json.JSONDecodeError, KeyError, OSError) as exc:
        log.warning("nav_history.json unreadable (%s) — starting with empty history", exc)
        return []


def _save_nav_history(points: list[NavPoint]) -> None:
    NAV_PATH.parent.mkdir(parents=True, exist_ok=True)
    NAV_PATH.write_text(json.dumps({"nav": points}, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Price query
# ---------------------------------------------------------------------------

def _fetch_close_prices(symbols: list[str], trade_date: date) -> dict[str, float]:
    """
    Query adjusted_prices for close_adj on a specific date.
    Returns {} when the date is a weekend/holiday (no rows).
    """
    if not symbols:
        return {}
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(adj_prices_table.c.symbol, adj_prices_table.c.close_adj)
            .where(adj_prices_table.c.symbol.in_(symbols))
            .where(adj_prices_table.c.trade_date == trade_date)
        ).fetchall()
    return {r.symbol: float(r.close_adj) for r in rows if r.close_adj is not None}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def backfill_nav_on_startup(
    holdings: list[dict] | None = None,
    idle_cash: float = 0.0,
) -> list[NavPoint]:
    """
    Detect gaps in nav_history.json since inception and fill them using the
    supplied holdings snapshot and adjusted_prices close prices.

    Args:
        holdings:  List of {"symbol": str, "qty": int} dicts representing the
                   most recently known Strategy B positions. Defaults to [].
        idle_cash: Uninvested cash sitting in the account.

    Returns the merged, sorted NAV history (existing + newly-filled points).
    The result is also written back to NAV_PATH.
    """
    holdings = holdings or []
    active = [(h["symbol"], int(h.get("qty", 0))) for h in holdings if h.get("qty", 0) > 0]
    symbols = [sym for sym, _ in active]

    existing = _load_nav_history()
    existing_dates = {p["date"] for p in existing}

    # Determine start date: first date in history, or DATA_START_DATE if no history
    if existing:
        start = date.fromisoformat(min(existing_dates))
    else:
        try:
            start = date.fromisoformat(config.DATA_START_DATE)
        except ValueError:
            start = date.today() - timedelta(days=365)

    yesterday = date.today() - timedelta(days=1)

    if start > yesterday:
        log.info("NAV backfill: start date %s is in the future — nothing to fill", start)
        return existing

    if not active and not idle_cash:
        log.info("NAV backfill: no holdings and no idle cash — skipping")
        return existing

    # Enumerate every calendar day in range; skip dates already present
    missing: list[date] = []
    d = start
    while d <= yesterday:
        if d.isoformat() not in existing_dates:
            missing.append(d)
        d += timedelta(days=1)

    if not missing:
        log.info("NAV backfill: history is complete (%d points), no gaps found", len(existing))
        return existing

    log.info(
        "NAV backfill: filling %d missing dates for symbols %s",
        len(missing), symbols or ["(cash only)"],
    )

    new_points: list[NavPoint] = []
    for gap_date in missing:
        if symbols:
            prices = _fetch_close_prices(symbols, gap_date)
            if not prices:
                # No prices → weekend / holiday → skip
                continue
            nav = sum(qty * prices.get(sym, 0.0) for sym, qty in active) + idle_cash
        else:
            # Cash-only portfolio — no price data needed
            nav = idle_cash

        if nav > 0.0:
            new_points.append({"date": gap_date.isoformat(), "nav": round(nav, 2)})

    if new_points:
        merged = sorted(existing + new_points, key=lambda p: p["date"])
        _save_nav_history(merged)
        log.info(
            "NAV backfill: added %d new points — total history now %d points",
            len(new_points), len(merged),
        )
        return merged

    log.info("NAV backfill: no new tradeable dates found in gap — history unchanged")
    return existing
