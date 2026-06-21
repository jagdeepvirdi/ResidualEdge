"""
Strategy B engine: feature extraction → EN scoring → rebalance → dashboard snapshot.

Also pulls upcoming/recent dividend events for the current top-N holdings
so the DividendTracker panel stays live.

SAFETY: no broker calls anywhere in this module.  All output is read-only
state for the SSE dashboard.
"""
import logging
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import dividend_ledger
from strategy_b.features import extract_features
from strategy_b.rebalancer import HoldingAllocation, rebalance
from strategy_b.scorer import score_stocks

log = logging.getLogger(__name__)

_DIV_LOOKBACK_DAYS = 90   # show dividends ex-dated up to this many days ago
_DIV_LOOKAHEAD_DAYS = 180 # and this many days ahead


@dataclass
class DividendEvent:
    symbol: str
    ex_date: date
    payout_date: date | None
    amount_per_share: float
    cash_credited: bool

    @property
    def status(self) -> str:
        today = date.today()
        if self.ex_date > today:
            return "announced"
        if self.payout_date and self.payout_date <= today and self.cash_credited:
            return "paid"
        return "up"

    @property
    def ex_label(self) -> str:
        return f"{self.ex_date.day} {self.ex_date.strftime('%b')}"  # e.g. "12 Jun"


@dataclass
class StrategyBSnapshot:
    holdings: list[HoldingAllocation]
    dividends: list[DividendEvent]
    capital: float
    n_scored: int            # total stocks that went through EN scoring
    en_alpha: float          # regularisation strength used
    en_l1_ratio: float       # Lasso/Ridge mix used
    kelly_fraction: float = 0.0   # Half-Kelly advisory fraction (Priority 4-C)


def _load_dividends_for_symbols(symbols: set[str]) -> list[DividendEvent]:
    """Fetch dividend events for the current holdings within the display window."""
    if not symbols:
        return []

    today = date.today()
    lo = today - timedelta(days=_DIV_LOOKBACK_DAYS)
    hi = today + timedelta(days=_DIV_LOOKAHEAD_DAYS)

    with get_engine().connect() as conn:
        rows = conn.execute(
            select(
                dividend_ledger.c.symbol,
                dividend_ledger.c.ex_date,
                dividend_ledger.c.payout_date,
                dividend_ledger.c.amount_per_share,
                dividend_ledger.c.cash_credited,
            )
            .where(dividend_ledger.c.symbol.in_(list(symbols)))
            .where(dividend_ledger.c.ex_date >= lo)
            .where(dividend_ledger.c.ex_date <= hi)
            .order_by(dividend_ledger.c.ex_date)
        ).fetchall()

    events: list[DividendEvent] = []
    for r in rows:
        events.append(DividendEvent(
            symbol=r.symbol,
            ex_date=r.ex_date if isinstance(r.ex_date, date) else r.ex_date.date(),
            payout_date=(
                r.payout_date if isinstance(r.payout_date, date) else
                r.payout_date.date() if r.payout_date else None
            ),
            amount_per_share=float(r.amount_per_share),
            cash_credited=bool(r.cash_credited),
        ))
    return events


def run_strategy_b() -> StrategyBSnapshot:
    """
    Full Strategy B cycle.  Returns a snapshot for dashboard display.
    Never touches a live broker endpoint.
    """
    log.info("Strategy B: starting feature extraction")
    features = extract_features()

    if not features:
        log.warning("Strategy B: no feature data — returning empty snapshot")
        return StrategyBSnapshot(
            holdings=[], dividends=[], capital=config.STRATEGY_B_CAPITAL,
            n_scored=0, en_alpha=config.STRATEGY_B_EN_ALPHA,
            en_l1_ratio=config.STRATEGY_B_EN_L1_RATIO,
        )

    scored = score_stocks(features)
    log.info("Strategy B: %d stocks scored", len(scored))

    # Save latest scored stocks for conviction engine
    import json
    from pathlib import Path
    b_signals_path = Path("data/signals/strategy_b_latest.json")
    b_signals_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(b_signals_path, "w", encoding="utf-8") as f:
            json.dump({s.symbol: {"score": s.score, "current_price": s.current_price, "div_yield": s.div_yield} for s in scored}, f, indent=2)
        log.info("Saved Strategy B latest signals to %s", b_signals_path)
    except Exception as exc:
        log.error("Failed to save Strategy B signals: %s", exc)

    holdings = rebalance(scored)
    holding_symbols = {h.symbol for h in holdings}
    dividends = _load_dividends_for_symbols(holding_symbols)

    log.info(
        "Strategy B complete: top=%d holdings, %d dividend events",
        len(holdings), len(dividends),
    )

    kelly_f = holdings[0].kelly_fraction if holdings else 0.0

    return StrategyBSnapshot(
        holdings=holdings,
        dividends=dividends,
        capital=config.STRATEGY_B_CAPITAL,
        n_scored=len(scored),
        en_alpha=config.STRATEGY_B_EN_ALPHA,
        en_l1_ratio=config.STRATEGY_B_EN_L1_RATIO,
        kelly_fraction=kelly_f,
    )
