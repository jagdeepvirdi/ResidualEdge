"""
Analytics Arbiter: compute all performance metrics from daily return arrays.

All metrics are computed on daily returns; annualisation uses 252 trading days.
"""
import logging
from dataclasses import dataclass

import numpy as np

log = logging.getLogger(__name__)

_ANNUALISE = 252.0


@dataclass
class StrategyStats:
    information_ratio: float
    max_drawdown_pct: float      # negative fraction, e.g. -0.124
    max_drawdown_days: int       # calendar days at max DD trough
    sharpe_30d: float            # latest rolling 30-day annualised Sharpe
    alpha_vs_nifty_pct: float    # OLS intercept × 252, expressed as %


def information_ratio(
    returns: np.ndarray,
    benchmark: np.ndarray | None = None,
) -> float:
    """
    IR = mean(active_return) / std(active_return) × √252.

    For market-neutral Strategy A, pass benchmark=None (active_return = raw return).
    For long-only Strategy B, pass nifty_returns as benchmark.
    """
    active = returns - benchmark if benchmark is not None else returns
    if len(active) < 5:
        return 0.0
    std = float(np.std(active, ddof=1))
    if std == 0:
        return 0.0
    return float(np.mean(active) / std * np.sqrt(_ANNUALISE))


def max_drawdown(nav: np.ndarray) -> tuple[float, int]:
    """
    Returns (max_drawdown_fraction, max_drawdown_duration_days).

    max_drawdown_fraction is ≤ 0 (e.g. -0.124 means -12.4% drawdown).
    Duration is the number of consecutive days the NAV remained below its
    running peak at the point of maximum trough.
    """
    if len(nav) < 2:
        return 0.0, 0

    running_peak = np.maximum.accumulate(nav)
    dd_series = (nav - running_peak) / running_peak  # ≤ 0

    worst_idx = int(np.argmin(dd_series))
    max_dd = float(dd_series[worst_idx])

    # Duration: walk back from trough to find when the peak was last reached
    peak_val = running_peak[worst_idx]
    peak_idx = worst_idx
    while peak_idx > 0 and nav[peak_idx - 1] < peak_val:
        peak_idx -= 1
    duration = worst_idx - peak_idx

    return max_dd, duration


def rolling_sharpe(returns: np.ndarray, window: int = 30) -> float:
    """Latest rolling-window annualised Sharpe ratio."""
    if len(returns) < window:
        window = len(returns)
    if window < 5:
        return 0.0
    w = returns[-window:]
    std = float(np.std(w, ddof=1))
    if std == 0:
        return 0.0
    return float(np.mean(w) / std * np.sqrt(_ANNUALISE))


def alpha_vs_nifty(
    returns: np.ndarray,
    nifty_returns: np.ndarray,
) -> float:
    """
    OLS: r_portfolio = α + β·r_nifty.
    Returns annualised alpha in percentage (α × 252 × 100).
    """
    n = min(len(returns), len(nifty_returns))
    if n < 5:
        return 0.0
    r = returns[:n]
    m = nifty_returns[:n]
    X = np.column_stack([np.ones(n), m])
    coeffs, _, _, _ = np.linalg.lstsq(X, r, rcond=None)
    daily_alpha = float(coeffs[0])
    return round(daily_alpha * _ANNUALISE * 100, 3)   # annualised %


def build_stats(
    returns: np.ndarray,
    nav: np.ndarray,
    nifty_returns: np.ndarray | None,
    is_market_neutral: bool,
) -> StrategyStats:
    """
    Compute all metrics for one strategy.

    is_market_neutral=True  → IR uses raw returns (no benchmark subtraction).
    is_market_neutral=False → IR uses (returns − nifty_returns) as active return.
    """
    benchmark = None if is_market_neutral else nifty_returns
    ir   = information_ratio(returns, benchmark)
    md, md_days = max_drawdown(nav)
    sr   = rolling_sharpe(returns)
    alph = alpha_vs_nifty(returns, nifty_returns) if nifty_returns is not None else 0.0

    return StrategyStats(
        information_ratio=round(ir, 3),
        max_drawdown_pct=round(md, 4),
        max_drawdown_days=md_days,
        sharpe_30d=round(sr, 3),
        alpha_vs_nifty_pct=round(alph, 3),
    )
