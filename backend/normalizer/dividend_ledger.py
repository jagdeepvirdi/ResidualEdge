"""
Dividend Ledger manager.

Reads dividends from corporate_actions and populates dividend_ledger with:
  - estimated payout_date (ex_date + PAYOUT_LAG_DAYS)
  - cash_credited flag (True if payout_date <= today)

Daily cron can call flag_credited_dividends() to mark newly due payouts.
"""
import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select, update

import publisher
from db.connection import get_engine
from db.models import corporate_actions, dividend_ledger, equities
from db.upsert import upsert_rows

log = logging.getLogger(__name__)

PAYOUT_LAG_DAYS = 30  # approximate T+30 for NSE dividend payouts after ex-date


def populate_dividend_ledger(symbols: list[str] | None = None) -> int:
    engine = get_engine()
    now   = datetime.now(tz=timezone.utc)
    today = date.today()

    with engine.connect() as conn:
        if symbols is None:
            symbols = [r.symbol for r in conn.execute(select(equities.c.symbol)).fetchall()]

        cas = conn.execute(
            select(corporate_actions).where(
                corporate_actions.c.symbol.in_(symbols),
                corporate_actions.c.action_type == "dividend",
            )
        ).fetchall()

    rows: list[dict] = []
    for ca in cas:
        payout = ca.ex_date + timedelta(days=PAYOUT_LAG_DAYS)
        credited = today >= payout
        rows.append({
            "symbol":           ca.symbol,
            "ex_date":          ca.ex_date,
            "record_date":      None,
            "payout_date":      payout,
            "amount_per_share": float(ca.amount),
            "currency":         "INR",
            "cash_credited":    credited,
            "credited_at":      payout if credited else None,
            "source":           ca.source,
            "created_at":       now,
        })

    if rows:
        with engine.begin() as conn:
            upsert_rows(
                conn, dividend_ledger, rows,
                conflict_cols=["symbol", "ex_date"],
                update_cols=["payout_date", "amount_per_share", "cash_credited", "credited_at"],
            )

    log.info("populate_dividend_ledger: %d entries upserted", len(rows))
    return len(rows)


def flag_credited_dividends() -> int:
    """Mark any ledger entries with payout_date <= today as cash_credited=True."""
    today = date.today()
    with get_engine().begin() as conn:
        result = conn.execute(
            update(dividend_ledger)
            .where(
                dividend_ledger.c.payout_date <= today,
                dividend_ledger.c.cash_credited.is_(False),
            )
            .values(cash_credited=True, credited_at=today)
        )
    n = result.rowcount
    if n:
        log.info("flag_credited_dividends: marked %d dividends as credited", n)
    return n
