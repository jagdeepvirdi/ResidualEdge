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
from datetime import date, timedelta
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
    vol_14d: float  # annualised 14-day rolling vol, %
    threshold: float  # vol ceiling, %
    kelly_f: float  # full Kelly fraction (informational)
    half_kelly: float  # Half-Kelly — recommended position-size fraction
    is_blocked: bool  # True → do not allocate
    reason: str = ""  # human-readable reason when blocked


def compute_vol_14d(symbol: str) -> float:
    """
    Annualised rolling 14-day volatility from adjusted_prices.
    Returns 0.0 when there is insufficient history.
    """
    lookback_date = date.today() - timedelta(days=60)  # fetch extra buffer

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
    annualised_pct = daily_std * (252**0.5) * 100
    return round(annualised_pct, 2)


def compute_per_stock_kelly_params(
    symbol: str,
    lookback_days: int = 252,
) -> tuple[float, float, float]:
    """
    Derive (win_rate, avg_win_pct, avg_loss_pct) from the stock's own daily return history.
    Falls back to config defaults when there is insufficient history (< 30 trading days).
    """
    lookback_date = date.today() - timedelta(days=lookback_days + 40)

    with get_engine().connect() as conn:
        rows = conn.execute(
            select(adjusted_prices.c.close_adj)
            .where(adjusted_prices.c.symbol == symbol)
            .where(adjusted_prices.c.trade_date >= lookback_date)
            .order_by(adjusted_prices.c.trade_date)
        ).fetchall()

    if len(rows) < 30:
        return (
            config.RISK_KELLY_WIN_RATE,
            config.RISK_KELLY_AVG_WIN,
            config.RISK_KELLY_AVG_LOSS,
        )

    prices = pd.Series([float(r.close_adj) for r in rows])
    returns = prices.pct_change().dropna().tail(lookback_days)

    if len(returns) < 20:
        return (
            config.RISK_KELLY_WIN_RATE,
            config.RISK_KELLY_AVG_WIN,
            config.RISK_KELLY_AVG_LOSS,
        )

    wins = returns[returns > 0]
    losses = returns[returns < 0]

    win_rate = len(wins) / len(returns)
    avg_win = float(wins.mean()) if len(wins) > 0 else config.RISK_KELLY_AVG_WIN
    avg_loss = (
        float(losses.abs().mean()) if len(losses) > 0 else config.RISK_KELLY_AVG_LOSS
    )

    # Clamp to sane ranges to avoid extreme Kelly values
    win_rate = max(0.35, min(win_rate, 0.75))
    avg_win = max(0.001, min(avg_win, 0.05))
    avg_loss = max(0.001, min(avg_loss, 0.05))

    return (win_rate, avg_win, avg_loss)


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

    for sym in symbols:
        vol = compute_vol_14d(sym)
        threshold = config.RISK_VOL_THRESHOLD_DEFAULT
        is_blocked = vol > 0 and vol > threshold
        reason = (
            f"14d vol {vol:.1f}% exceeds ceiling {threshold:.1f}%" if is_blocked else ""
        )

        if is_blocked:
            log.warning("[GATEKEEPER] BLOCKED %s — %s", sym, reason)

        # Per-stock Kelly derived from each stock's own return distribution
        wr, avg_w, avg_l = compute_per_stock_kelly_params(sym)
        full_kelly = kelly_fraction(
            win_rate=wr, avg_win_pct=avg_w, avg_loss_pct=avg_l, half=False
        )
        hk = kelly_fraction(
            win_rate=wr,
            avg_win_pct=avg_w,
            avg_loss_pct=avg_l,
            half=config.RISK_KELLY_HALF,
        )

        results.append(
            GatekeeperResult(
                symbol=sym,
                vol_14d=vol,
                threshold=threshold,
                kelly_f=full_kelly,
                half_kelly=hk,
                is_blocked=is_blocked,
                reason=reason,
            )
        )

    blocked_count = sum(1 for r in results if r.is_blocked)
    log.info(
        "[GATEKEEPER] Checked %d symbols — %d blocked (vol > %.1f%%)",
        len(results),
        blocked_count,
        config.RISK_VOL_THRESHOLD_DEFAULT,
    )
    return results


def check_sector_concentration(
    holdings: list[dict],
    max_sector_pct: float = 30.0,
) -> list[dict]:
    """Check if any sector exceeds max_sector_pct of total portfolio capital.

    Args:
        holdings: list of dicts with at least 'sector' and 'current_value_rs' keys.
        max_sector_pct: threshold % — default 30% per ISSUE-055 spec.

    Returns:
        list of {sector, pct, breached} dicts sorted by pct descending.
    """
    total = sum(h.get("current_value_rs") or 0.0 for h in holdings)
    if total <= 0:
        return []

    sector_map: dict[str, float] = {}
    for h in holdings:
        sec = h.get("sector") or "Unknown"
        sector_map[sec] = sector_map.get(sec, 0.0) + (h.get("current_value_rs") or 0.0)

    results = []
    for sec, val in sorted(sector_map.items(), key=lambda x: -x[1]):
        pct = val / total * 100
        breached = pct > max_sector_pct
        if breached:
            log.warning(
                "[GATEKEEPER] Sector concentration breach: %s = %.1f%% > %.1f%%",
                sec,
                pct,
                max_sector_pct,
            )
        results.append({"sector": sec, "pct": round(pct, 1), "breached": breached})

    return results


def compute_portfolio_var(
    holdings: list[dict],
    confidence: float = 0.95,
    lookback_days: int = 252,
) -> float:
    """
    Historical simulation 1-day portfolio VaR at the given confidence level.
    Returns a positive ₹ amount (worst-case 1-day loss); 0.0 when data is insufficient.

    Args:
        holdings:     List of holding dicts from holdings_b.json
                      (keys: tkr, invested_rs, current_value_rs).
        confidence:   VaR confidence level (default 0.95 → 95% VaR).
        lookback_days: Rolling window of daily returns (default 252 trading days).
    """
    if not holdings:
        return 0.0

    total_invested = sum(float(h.get("invested_rs") or 0) for h in holdings)
    if total_invested <= 0:
        return 0.0

    lookback_date = date.today() - timedelta(days=lookback_days + 40)
    price_data: dict[str, pd.Series] = {}

    for h in holdings:
        sym = h.get("tkr", "")
        if not sym:
            continue
        try:
            with get_engine().connect() as conn:
                rows = conn.execute(
                    select(adjusted_prices.c.trade_date, adjusted_prices.c.close_adj)
                    .where(adjusted_prices.c.symbol == sym)
                    .where(adjusted_prices.c.trade_date >= lookback_date)
                    .order_by(adjusted_prices.c.trade_date)
                ).fetchall()
            if len(rows) >= 30:
                price_data[sym] = pd.Series(
                    {r.trade_date: float(r.close_adj) for r in rows}
                )
        except Exception:
            continue

    if not price_data:
        return 0.0

    prices_df = pd.DataFrame(price_data).sort_index()
    returns_df = prices_df.pct_change().dropna(how="all").tail(lookback_days)

    if len(returns_df) < 20:
        return 0.0

    portfolio_return = pd.Series(0.0, index=returns_df.index)
    for h in holdings:
        sym = h.get("tkr", "")
        invested = float(h.get("invested_rs") or 0)
        if sym in returns_df.columns and total_invested > 0:
            weight = invested / total_invested
            portfolio_return += returns_df[sym].fillna(0) * weight

    daily_pnl = portfolio_return * total_invested
    var = float(np.percentile(daily_pnl.dropna(), (1.0 - confidence) * 100))
    return round(abs(var), 2)


def check_intraday_circuit_breaker(
    holdings: list[dict],
) -> tuple[bool, str, float]:
    """
    Compare current portfolio value vs invested capital.
    Returns (should_halt, reason, pnl_pct).

    Triggers when portfolio P&L % < RISK_INTRADAY_HALT_THRESHOLD_PCT.
    Returns current_value_rs and invested_rs from holding dicts; 0.0 when unavailable.
    """
    threshold = config.RISK_INTRADAY_HALT_THRESHOLD_PCT

    total_invested = sum(float(h.get("invested_rs") or 0) for h in holdings)
    total_current = sum(float(h.get("current_value_rs") or 0) for h in holdings)

    if total_invested <= 0:
        return False, "", 0.0

    pnl_pct = ((total_current - total_invested) / total_invested) * 100.0

    if pnl_pct < threshold:
        reason = (
            f"Portfolio P&L {pnl_pct:+.2f}% breached auto-halt threshold "
            f"{threshold:.1f}%"
        )
        return True, reason, pnl_pct

    return False, "", pnl_pct
