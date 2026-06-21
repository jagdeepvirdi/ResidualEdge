"""
Successive orthogonalization: extract idiosyncratic residual z_j for each asset.

Algorithm:
  z_0 = Nifty 50 returns (market factor)
  z_1 = sector equal-weight return, residualized against z_0 (per-sector)
  z_j = asset return residualized against [z_0, z_1_for_its_sector]

Each z_j is orthogonal to both market and sector — it is the pure
idiosyncratic component that Strategy A trades against.
"""
import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import adjusted_prices, equities, macro_data

log = logging.getLogger(__name__)

NIFTY_TICKER = "^NSEI"
MIN_OBS = 30  # minimum non-NaN observations to attempt regression


@dataclass
class ResidualResult:
    symbol: str
    sector: str | None
    residuals: pd.Series       # DatetimeIndex → float (idiosyncratic daily return)
    beta_market: float         # sensitivity to Nifty 50
    beta_sector: float | None  # sensitivity to sector factor (None if no sector data)


def _ols_residual(y: np.ndarray, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    OLS: y ~ 1 + X. Returns (residuals, slope_coefficients).
    Intercept is prepended internally; only slopes are returned.
    """
    X_aug = np.column_stack([np.ones(len(y)), X])
    coeffs, _, _, _ = np.linalg.lstsq(X_aug, y, rcond=None)
    return y - X_aug @ coeffs, coeffs[1:]


def _load_asset_returns(window_days: int) -> pd.DataFrame:
    """Pivot of adjusted close → daily pct_change for all symbols, last window_days rows."""
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(
                adjusted_prices.c.symbol,
                adjusted_prices.c.trade_date,
                adjusted_prices.c.close_adj,
            ).order_by(adjusted_prices.c.trade_date)
        ).fetchall()

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows, columns=["symbol", "trade_date", "close_adj"])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    pivot = (
        df.pivot(index="trade_date", columns="symbol", values="close_adj")
        .sort_index()
        .pct_change()
        .iloc[1:]
    )
    if len(pivot) > window_days:
        pivot = pivot.iloc[-window_days:]
    return pivot


def _load_nifty_returns(window_days: int) -> pd.Series:
    """Daily returns for ^NSEI from macro_data, last window_days rows."""
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(macro_data.c.trade_date, macro_data.c.daily_return)
            .where(macro_data.c.ticker == NIFTY_TICKER)
            .order_by(macro_data.c.trade_date)
        ).fetchall()

    if not rows:
        return pd.Series(dtype=float)

    df = pd.DataFrame(rows, columns=["trade_date", "daily_return"])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    series = df.set_index("trade_date")["daily_return"].astype(float)
    if len(series) > window_days:
        series = series.iloc[-window_days:]
    return series


def _load_sectors() -> dict[str, str | None]:
    """Return {symbol: sector} for all equities."""
    with get_engine().connect() as conn:
        rows = conn.execute(select(equities.c.symbol, equities.c.sector)).fetchall()
    return {r.symbol: r.sector for r in rows}


def _build_sector_factors(
    asset_returns: pd.DataFrame,
    nifty_z0: np.ndarray,
    sectors: dict[str, str | None],
    common_index: pd.DatetimeIndex,
) -> dict[str, np.ndarray]:
    """
    For each sector, compute equal-weight member return, residualize against z_0.
    Returns {sector_name: z1_array} aligned to common_index.
    """
    sector_members: dict[str, list[str]] = {}
    for sym in asset_returns.columns:
        s = sectors.get(sym)
        if s:
            sector_members.setdefault(s, []).append(sym)

    sector_factors: dict[str, np.ndarray] = {}
    for sector, members in sector_members.items():
        valid = [m for m in members if m in asset_returns.columns]
        if len(valid) < 2:
            continue

        sector_ret = asset_returns[valid].mean(axis=1).reindex(common_index).values.astype(float)
        mask = ~np.isnan(sector_ret) & ~np.isnan(nifty_z0)
        if mask.sum() < MIN_OBS:
            continue

        residual_vals, _ = _ols_residual(sector_ret[mask], nifty_z0[mask].reshape(-1, 1))
        z1 = np.full(len(nifty_z0), np.nan)
        z1[mask] = residual_vals
        sector_factors[sector] = z1

    return sector_factors


def compute_residuals(window_days: int | None = None) -> list[ResidualResult]:
    """
    Run successive orthogonalization for all assets over last window_days.
    Returns one ResidualResult per symbol with sufficient data.
    """
    if window_days is None:
        window_days = config.STRATEGY_A_WINDOW_DAYS

    asset_returns = _load_asset_returns(window_days)
    nifty_returns = _load_nifty_returns(window_days)
    sectors = _load_sectors()

    if asset_returns.empty or nifty_returns.empty:
        log.warning("Strategy A: no return data available — orthogonalization skipped")
        return []

    common_index: pd.DatetimeIndex = asset_returns.index.intersection(nifty_returns.index)
    if len(common_index) < MIN_OBS:
        log.warning("Strategy A: only %d common dates — insufficient", len(common_index))
        return []

    asset_returns = asset_returns.reindex(common_index)
    z0 = nifty_returns.reindex(common_index).values.astype(float)

    sector_factors = _build_sector_factors(asset_returns, z0, sectors, common_index)

    results: list[ResidualResult] = []

    for symbol in asset_returns.columns:
        r_j = asset_returns[symbol].values.astype(float)
        sector = sectors.get(symbol)
        z1 = sector_factors.get(sector) if sector else None

        if z1 is not None:
            mask = ~np.isnan(r_j) & ~np.isnan(z0) & ~np.isnan(z1)
        else:
            mask = ~np.isnan(r_j) & ~np.isnan(z0)

        if mask.sum() < MIN_OBS:
            continue

        if z1 is not None:
            X = np.column_stack([z0[mask], z1[mask]])
            residual_arr, coeffs = _ols_residual(r_j[mask], X)
            beta_mkt = float(coeffs[0])
            beta_sec = float(coeffs[1])
        else:
            residual_arr, coeffs = _ols_residual(r_j[mask], z0[mask].reshape(-1, 1))
            beta_mkt = float(coeffs[0])
            beta_sec = None

        residual_series = pd.Series(residual_arr, index=common_index[mask], name=symbol)

        results.append(ResidualResult(
            symbol=symbol,
            sector=sector,
            residuals=residual_series,
            beta_market=beta_mkt,
            beta_sector=beta_sec,
        ))

    log.info("Strategy A orthogonalization: %d/%d symbols produced residuals",
             len(results), len(asset_returns.columns))
    return results
