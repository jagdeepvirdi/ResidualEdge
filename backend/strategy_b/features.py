"""
Feature extraction for Strategy B: Saturated Capital Compounder.

For each active equity in the DB, compute:
  div_yield        — trailing-12m dividends / current price
  div_consistency  — fraction of the last 5 calendar years that had ≥1 dividend
  div_growth       — normalised slope of annual dividend totals (YoY trend)
  log_mktcap       — latest log(market-cap) from log_features
  log_adtv         — latest log(avg-daily-traded-value) from log_features
  momentum_1y      — 252-day price return from adjusted_prices
  volatility_252d  — annualised 252-day std of daily returns

All values are floats; NaN is acceptable (handled in scorer).
"""

import logging
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import select

from db.connection import get_engine
from db.models import (
    adjusted_prices,
    corporate_actions,
    equities,
    log_features,
)

log = logging.getLogger(__name__)

_LOOKBACK_YEARS = 5
_ANNUAL_TRADING_DAYS = 252


@dataclass
class StockFeatures:
    symbol: str
    current_price: float
    div_yield: float
    div_consistency: float  # 0 – 1
    div_growth: float  # normalised; can be negative
    log_mktcap: float | None
    log_adtv: float | None
    momentum_1y: float
    volatility_252d: float
    # Priority 4-A/4-B enhancements (default 0.0 for backward compat)
    dharma_score: float = 0.0  # 0–1; Buffett quality + legend conviction
    fii_z_score: float = 0.0  # rolling 20d net FII volume z-score


def _load_price_series() -> dict[str, pd.Series]:
    """Load adjusted close series per symbol (DatetimeIndex → float)."""
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(
                adjusted_prices.c.symbol,
                adjusted_prices.c.trade_date,
                adjusted_prices.c.close_adj,
            ).order_by(adjusted_prices.c.trade_date)
        ).fetchall()

    if not rows:
        return {}

    df = pd.DataFrame(rows, columns=["symbol", "trade_date", "close_adj"])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df["close_adj"] = pd.to_numeric(df["close_adj"], errors="coerce")
    out: dict[str, pd.Series] = {}
    for sym, grp in df.groupby("symbol"):
        out[str(sym)] = grp.set_index("trade_date")["close_adj"].sort_index()
    return out


def _load_dividend_series() -> dict[str, pd.DataFrame]:
    """
    Load dividends already ex-dated, per symbol (ex_date, amount_per_share).

    Read from corporate_actions, which every fetch updates; dividend_ledger is
    filled by a separate step and can lag behind.
    """
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(
                corporate_actions.c.symbol,
                corporate_actions.c.ex_date,
                corporate_actions.c.amount,
            )
            .where(corporate_actions.c.action_type == "dividend")
            .where(corporate_actions.c.ex_date <= date.today())
            .order_by(corporate_actions.c.ex_date)
        ).fetchall()

    if not rows:
        return {}

    df = pd.DataFrame(rows, columns=["symbol", "ex_date", "amount_per_share"])
    df["ex_date"] = pd.to_datetime(df["ex_date"])
    df["amount_per_share"] = pd.to_numeric(df["amount_per_share"], errors="coerce")
    out: dict[str, pd.DataFrame] = {}
    for sym, grp in df.groupby("symbol"):
        out[str(sym)] = grp.reset_index(drop=True)
    return out


def _load_log_features() -> dict[str, tuple[float | None, float | None]]:
    """Return {symbol: (latest_log_mktcap, latest_log_adtv)}."""
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(
                log_features.c.symbol,
                log_features.c.trade_date,
                log_features.c.log_market_cap,
                log_features.c.log_adtv,
            ).order_by(log_features.c.trade_date)
        ).fetchall()

    if not rows:
        return {}

    df = pd.DataFrame(
        rows, columns=["symbol", "trade_date", "log_market_cap", "log_adtv"]
    )
    df[["log_market_cap", "log_adtv"]] = df[["log_market_cap", "log_adtv"]].apply(
        pd.to_numeric, errors="coerce"
    )
    # Keep the latest row per symbol
    latest = df.sort_values("trade_date").groupby("symbol").last()
    out: dict[str, tuple[float | None, float | None]] = {}
    for sym, row in latest.iterrows():
        lmc = float(row["log_market_cap"]) if pd.notna(row["log_market_cap"]) else None
        ladtv = float(row["log_adtv"]) if pd.notna(row["log_adtv"]) else None
        out[str(sym)] = (lmc, ladtv)
    return out


def _load_active_symbols() -> list[str]:
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(equities.c.symbol).where(equities.c.is_active.is_(True))
        ).fetchall()
    return [r.symbol for r in rows]


def _div_features(
    sym: str,
    div_df: pd.DataFrame,
    current_price: float,
    as_of: date | None = None,
) -> tuple[float, float, float]:
    """Return (div_yield, div_consistency, div_growth) as of a date (default today)."""
    if div_df.empty:
        return 0.0, 0.0, 0.0

    today = as_of or date.today()
    cutoff_12m = pd.Timestamp(today - timedelta(days=365))
    cutoff_5y = pd.Timestamp(today - timedelta(days=365 * _LOOKBACK_YEARS))

    recent = div_df[div_df["ex_date"] >= cutoff_12m]
    past_5y = div_df[div_df["ex_date"] >= cutoff_5y]

    # Trailing-12m yield
    ttm_divs = float(recent["amount_per_share"].sum())
    div_yield = ttm_divs / current_price if current_price > 0 else 0.0

    # Consistency: fraction of past _LOOKBACK_YEARS calendar years with ≥1 dividend
    if past_5y.empty:
        div_consistency = 0.0
    else:
        years_with_div = past_5y["ex_date"].dt.year.nunique()
        div_consistency = min(years_with_div / _LOOKBACK_YEARS, 1.0)

    # Growth: OLS slope of annual dividend totals, normalised by mean annual dividend
    annual = (
        past_5y.groupby(past_5y["ex_date"].dt.year)["amount_per_share"]
        .sum()
        .sort_index()
    )
    if len(annual) < 2:
        div_growth = 0.0
    else:
        x = np.arange(len(annual), dtype=float)
        y = annual.values.astype(float)
        X = np.column_stack([np.ones(len(x)), x])
        coeffs, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
        slope = float(coeffs[1])
        mean_div = float(np.mean(y)) if np.mean(y) != 0 else 1.0
        div_growth = slope / abs(mean_div)  # normalise slope to fraction of mean

    return div_yield, div_consistency, div_growth


def _price_features(prices: pd.Series) -> tuple[float, float, float]:
    """Return (current_price, momentum_1y, volatility_252d)."""
    prices = prices.dropna()
    if prices.empty:
        return 0.0, 0.0, 0.0

    current_price = float(prices.iloc[-1])

    if len(prices) >= _ANNUAL_TRADING_DAYS:
        momentum_1y = float(prices.iloc[-1] / prices.iloc[-_ANNUAL_TRADING_DAYS] - 1)
        daily_ret = prices.pct_change().dropna().iloc[-_ANNUAL_TRADING_DAYS:]
    else:
        momentum_1y = float(prices.iloc[-1] / prices.iloc[0] - 1)
        daily_ret = prices.pct_change().dropna()

    vol = (
        float(daily_ret.std() * np.sqrt(_ANNUAL_TRADING_DAYS))
        if len(daily_ret) > 5
        else 0.0
    )
    return current_price, momentum_1y, vol


def extract_features() -> list[StockFeatures]:
    """
    Build a StockFeatures record for every active symbol that has
    at least an adjusted-price series in the DB.

    Also computes Priority 4-A/4-B signal layers (Dharma + FII); these
    default to 0.0 gracefully when data is unavailable.
    """
    from strategy_b.dharma import compute_dharma_scores
    from strategy_b.smart_money import get_fii_z_scores

    active = set(_load_active_symbols())
    price_map = _load_price_series()
    div_map = _load_dividend_series()
    log_map = _load_log_features()

    active_with_prices = [sym for sym in price_map if sym in active]

    # Batch-fetch Dharma scores and FII z-scores (graceful empty-dict fallback)
    dharma_map = compute_dharma_scores(active_with_prices)
    fii_map = get_fii_z_scores()

    results: list[StockFeatures] = []

    for sym, prices in price_map.items():
        if sym not in active:
            continue

        current_price, momentum_1y, vol = _price_features(prices)
        if current_price <= 0:
            continue

        div_df = div_map.get(sym, pd.DataFrame())
        dy, dc, dg = _div_features(sym, div_df, current_price)

        lmc, ladtv = log_map.get(sym, (None, None))

        results.append(
            StockFeatures(
                symbol=sym,
                current_price=current_price,
                div_yield=dy,
                div_consistency=dc,
                div_growth=dg,
                log_mktcap=lmc,
                log_adtv=ladtv,
                momentum_1y=momentum_1y,
                volatility_252d=vol,
                dharma_score=dharma_map.get(sym, 0.0),
                fii_z_score=fii_map.get(sym, 0.0),
            )
        )

    log.info("Strategy B features: %d active symbols extracted", len(results))
    return results
