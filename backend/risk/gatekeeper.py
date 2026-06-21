"""
Defensive Risk Gatekeeper.

Per-symbol checks:
  1. Volatility ceiling — rolling N-day annualised vol > threshold → BLOCK
  2. Kelly criterion    — f* = (p / avg_loss) − (q / avg_win), halved for live

The gatekeeper is purely advisory for Strategy A (paper); for Strategy B it
returns a hard BLOCK flag that the order router must respect before placing
any live order.

Results are broadcast via SSE so the dashboard updates in real time.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Sequence

import numpy as np
import pandas as pd
from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import adjusted_prices

log = logging.getLogger(__name__)


@dataclass
class GatekeeperResult:
    symbol: str
    vol_14d: float      # annualised 14-day rolling vol, %
    threshold: float    # vol ceiling, %
    kelly_f: float      # full Kelly fraction (informational)
    half_kelly: float   # Half-Kelly — recommended position-size fraction
    is_blocked: bool    # True → do not allocate
    reason: str = ""    # human-readable reason when blocked


def compute_vol_14d(symbol: str) -> float:
    """
    Annualised rolling 14-day volatility from adjusted_prices.
    Returns 0.0 when there is insufficient history.
    """
    lookback_date = date.today() - timedelta(days=60)   # fetch extra buffer

    with get_engine().connect() as conn:
        rows = conn.execute(
            select(adjusted_prices.c.close_adj)
            .where(adjusted_prices.c.symbol == symbol)
            .where(adjusted_prices.c.trade_date >= lookback_date)
            .order_by(adjusted_prices.c.trade_date)
        ).fetchall()

    if len(rows) < 5:
        log.debug("Insufficient price history for %s (%d rows)", symbol, len(rows))
        return 0.0

    prices = pd.Series([float(r.close_adj) for r in rows])
    returns = prices.pct_change().dropna().tail(config.RISK_VOL_WINDOW_DAYS)

    if len(returns) < 3:
        return 0.0

    daily_std = float(returns.std())
    annualised_pct = daily_std * (252 ** 0.5) * 100
    return round(annualised_pct, 2)


def kelly_fraction(
    win_rate: float,
    avg_win_pct: float,
    avg_loss_pct: float,
    half: bool = True,
) -> float:
    """
    Kelly criterion: f* = p / avg_loss − q / avg_win

    Args:
        win_rate:     Historical fraction of winning trades (0–1)
        avg_win_pct:  Average winning trade return as a fraction, e.g. 0.02 = 2 %
        avg_loss_pct: Average losing trade magnitude as a fraction, e.g. 0.018 = 1.8 %
        half:         If True, return Half-Kelly (recommended for live capital)

    Returns fraction clamped to [0, 0.25].
    """
    if avg_win_pct <= 0 or avg_loss_pct <= 0:
        return 0.0
    q = 1.0 - win_rate
    f_star = (win_rate / avg_loss_pct) - (q / avg_win_pct)
    f_clamped = max(0.0, min(f_star, 0.25))
    result = f_clamped / 2.0 if half else f_clamped
    return round(result, 4)


def run_gatekeeper(symbols: Sequence[str]) -> list[GatekeeperResult]:
    """
    Run volatility ceiling + Kelly checks for each symbol.
    Returns one GatekeeperResult per symbol.
    """
    results: list[GatekeeperResult] = []

    full_kelly = kelly_fraction(
        win_rate=config.RISK_KELLY_WIN_RATE,
        avg_win_pct=config.RISK_KELLY_AVG_WIN,
        avg_loss_pct=config.RISK_KELLY_AVG_LOSS,
        half=False,
    )
    hk = kelly_fraction(
        win_rate=config.RISK_KELLY_WIN_RATE,
        avg_win_pct=config.RISK_KELLY_AVG_WIN,
        avg_loss_pct=config.RISK_KELLY_AVG_LOSS,
        half=config.RISK_KELLY_HALF,
    )

    for sym in symbols:
        vol = compute_vol_14d(sym)
        threshold = config.RISK_VOL_THRESHOLD_DEFAULT
        is_blocked = vol > 0 and vol > threshold
        reason = f"14d vol {vol:.1f}% exceeds ceiling {threshold:.1f}%" if is_blocked else ""

        if is_blocked:
            log.warning("[GATEKEEPER] BLOCKED %s — %s", sym, reason)

        results.append(GatekeeperResult(
            symbol=sym,
            vol_14d=vol,
            threshold=threshold,
            kelly_f=full_kelly,
            half_kelly=hk,
            is_blocked=is_blocked,
            reason=reason,
        ))

    blocked_count = sum(1 for r in results if r.is_blocked)
    log.info(
        "[GATEKEEPER] Checked %d symbols — %d blocked (vol > %.1f%%)",
        len(results), blocked_count, config.RISK_VOL_THRESHOLD_DEFAULT,
    )
    return results
