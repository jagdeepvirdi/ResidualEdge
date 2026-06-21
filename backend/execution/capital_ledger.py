"""
Capital accumulation ledger for Strategy B.

Tracks all capital events (seed injection, monthly top-ups, withdrawals) in the
`capital_ledger_entries` DB table and derives the full set of dashboard fields:
  seed_capital, topups_total, total_invested, idle_cash,
  unrealised_pnl, realised_pnl, dividend_income, total_return_pct

All DB writes use `begin()` (auto-commit on success, rollback on error).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import capital_ledger_entries

log = logging.getLogger(__name__)

EventType = Literal["seed", "topup", "withdrawal"]


@dataclass
class CapitalSummary:
    seed_capital: float
    topups_total: float
    total_invested: float
    idle_cash: float
    unrealised_pnl: float
    realised_pnl: float
    dividend_income: float
    total_return_pct: float


def record_event(
    event_type: EventType,
    amount: float,
    notes: str = "",
) -> int:
    """
    Write a capital event to the DB.
    Returns the inserted row id.
    """
    if amount <= 0:
        raise ValueError(f"Capital event amount must be positive, got {amount}")

    with get_engine().begin() as conn:
        result = conn.execute(
            capital_ledger_entries.insert().values(
                event_type=event_type,
                amount=amount,
                notes=notes,
                created_at=datetime.now(),
            )
        )
        row_id: int = result.inserted_primary_key[0]

    log.info(
        "[LEDGER] Recorded %s: ₹%.2f  (id=%d, notes=%r)",
        event_type, amount, row_id, notes,
    )
    return row_id


def get_summary(
    market_value: float = 0.0,
    realised_pnl: float = 0.0,
    dividend_income: float = 0.0,
) -> CapitalSummary:
    """
    Compute capital summary from DB events + live portfolio values.

    Args:
        market_value:    Current market value of all holdings (from live prices or last known)
        realised_pnl:    Cumulative realised P&L from closed/trimmed positions
        dividend_income: Cumulative cash dividends received
    """
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(
                capital_ledger_entries.c.event_type,
                capital_ledger_entries.c.amount,
            )
        ).fetchall()

    seed = 0.0
    topups = 0.0
    withdrawals = 0.0

    for row in rows:
        amt = float(row.amount)
        if row.event_type == "seed":
            seed += amt
        elif row.event_type == "topup":
            topups += amt
        elif row.event_type == "withdrawal":
            withdrawals += amt

    # Fallback to config if no DB rows yet (first run before any seed event recorded)
    if seed == 0.0 and topups == 0.0:
        seed = config.STRATEGY_B_CAPITAL

    total_invested = seed + topups - withdrawals
    deployed = total_invested - max(0.0, total_invested - market_value)
    idle_cash = max(0.0, total_invested - deployed + realised_pnl + dividend_income)
    unrealised_pnl = market_value - deployed if deployed > 0 else 0.0

    total_return_pct = (
        round((unrealised_pnl + realised_pnl + dividend_income) / total_invested * 100, 2)
        if total_invested > 0
        else 0.0
    )

    return CapitalSummary(
        seed_capital=round(seed, 2),
        topups_total=round(topups, 2),
        total_invested=round(total_invested, 2),
        idle_cash=round(idle_cash, 2),
        unrealised_pnl=round(unrealised_pnl, 2),
        realised_pnl=round(realised_pnl, 2),
        dividend_income=round(dividend_income, 2),
        total_return_pct=total_return_pct,
    )
