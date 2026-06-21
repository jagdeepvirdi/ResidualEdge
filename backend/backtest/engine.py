"""
Unified Multi-Asset Backtesting Engine.

Runs a static-allocation simulation for both strategies over available history:

  Strategy A (market-neutral, paper):
    For each approved pair → daily P&L = long_return − short_return.
    Equal weight across pairs; transaction costs applied once at entry.

  Strategy B (long-only, CNC):
    Portfolio return = Σ(weight_i × return_i) across top-15 holdings.
    Transaction costs applied at initial entry and at each weekly rebalance date.

Both NAV series start at 1.0 and are compared against the Nifty 50 benchmark.
Side-by-side analytics (IR, max DD, rolling Sharpe, alpha) are returned for
the dashboard Analytics Arbiter panel.
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sqlalchemy import select

import config
from backtest.analytics import StrategyStats, build_stats
from backtest.costs import total_entry_cost_pct, total_exit_cost_pct
from backtest.state_matrix import StateMatrix, build_state_matrix
from db.connection import get_engine
from db.models import macro_data
from strategy_a.engine import StrategyASnapshot, run_strategy_a
from strategy_b.engine import StrategyBSnapshot, run_strategy_b

log = logging.getLogger(__name__)

NIFTY_TICKER = "^NSEI"
REBALANCE_DAYS = 5          # Strategy B weekly rebalance (every 5 trading days)
NAV_SAMPLE_STEP = 5         # send every Nth day to the frontend (weekly)
MIN_HISTORY_DAYS = 30


@dataclass
class NavPoint:
    date: str           # YYYY-MM-DD
    strat_a: float      # normalised NAV, start = 1.0
    strat_b: float
    nifty: float


@dataclass
class BacktestResult:
    strat_a: StrategyStats
    strat_b: StrategyStats
    nav: list[NavPoint]
    start_date: str
    end_date: str
    n_days: int
    computed_at: str


# --------------------------------------------------------------------------
# Nifty returns loader
# --------------------------------------------------------------------------

def _load_nifty_returns() -> pd.Series:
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
    return df.set_index("trade_date")["daily_return"].astype(float)


# --------------------------------------------------------------------------
# Strategy A simulation
# --------------------------------------------------------------------------

def _simulate_strategy_a(
    snap_a: StrategyASnapshot,
    matrix: StateMatrix,
    nifty_returns: pd.Series,
) -> tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]:
    """
    Returns (daily_returns, nav_series, dates_index).
    Empty arrays if no pairs or no data.
    """
    if not snap_a.pairs or matrix.df.empty:
        return np.array([]), np.array([1.0]), pd.DatetimeIndex([])

    # Collect valid pairs (both legs present in the state matrix)
    valid_pairs = [
        p for p in snap_a.pairs
        if p.long_symbol in matrix.symbols and p.short_symbol in matrix.symbols
    ]
    if not valid_pairs:
        return np.array([]), np.array([1.0]), pd.DatetimeIndex([])

    # Build pair return matrix on common dates
    pair_returns: list[pd.Series] = []
    for p in valid_pairs:
        long_close  = matrix.close(p.long_symbol)
        short_close = matrix.close(p.short_symbol)
        common = long_close.index.intersection(short_close.index)
        if len(common) < MIN_HISTORY_DAYS:
            continue
        long_r  = long_close.reindex(common).pct_change().fillna(0.0)
        short_r = short_close.reindex(common).pct_change().fillna(0.0)
        pair_returns.append((long_r - short_r).rename(f"{p.long_symbol}/{p.short_symbol}"))

    if not pair_returns:
        return np.array([]), np.array([1.0]), pd.DatetimeIndex([])

    pair_df = pd.concat(pair_returns, axis=1).dropna()
    portfolio_returns = pair_df.mean(axis=1)   # equal-weight across pairs

    # Apply one-time entry cost (amortised across the backtest period)
    avg_vol = float(matrix.df.get((valid_pairs[0].long_symbol, "volume"), pd.Series([1e6])).mean())
    entry_cost = total_entry_cost_pct(
        turnover=config.STRATEGY_B_CAPITAL,
        median_30d_volume=avg_vol,
        current_volume=avg_vol,
    )
    # Deduct from first trading day return
    returns_arr = portfolio_returns.values.astype(float)
    if len(returns_arr) > 0:
        returns_arr[0] -= entry_cost

    nav = np.cumprod(1.0 + returns_arr)
    nav = np.concatenate([[1.0], nav[:-1]])   # shift: NAV[t] is start-of-day value

    return returns_arr, nav, portfolio_returns.index


# --------------------------------------------------------------------------
# Strategy B simulation
# --------------------------------------------------------------------------

def _simulate_strategy_b(
    snap_b: StrategyBSnapshot,
    matrix: StateMatrix,
    nifty_returns: pd.Series,
) -> tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]:
    """
    Returns (daily_returns, nav_series, dates_index).
    """
    if not snap_b.holdings or matrix.df.empty:
        return np.array([]), np.array([1.0]), pd.DatetimeIndex([])

    valid = [(h.symbol, h.weight) for h in snap_b.holdings if h.symbol in matrix.symbols]
    if not valid:
        return np.array([]), np.array([1.0]), pd.DatetimeIndex([])

    symbols, weights = zip(*valid)
    weights_arr = np.array(weights, dtype=float)
    weights_arr /= weights_arr.sum()   # renormalise after dropping missing symbols

    # Align price series to common dates
    close_frames = [matrix.close(s).rename(s) for s in symbols]
    price_df = pd.concat(close_frames, axis=1).dropna()
    if len(price_df) < MIN_HISTORY_DAYS:
        return np.array([]), np.array([1.0]), pd.DatetimeIndex([])

    returns_df = price_df.pct_change().fillna(0.0)
    portfolio_returns = (returns_df * weights_arr).sum(axis=1)
    returns_arr = portfolio_returns.values.astype(float)

    # Transaction costs: initial entry + weekly rebalance
    avg_vol = float(matrix.df.get((symbols[0], "volume"), pd.Series([1e6])).mean())
    entry_cost = total_entry_cost_pct(
        turnover=config.STRATEGY_B_CAPITAL,
        median_30d_volume=avg_vol,
        current_volume=avg_vol,
    )
    rebal_cost = (
        total_exit_cost_pct(config.STRATEGY_B_CAPITAL, avg_vol, avg_vol)
        + total_entry_cost_pct(config.STRATEGY_B_CAPITAL, avg_vol, avg_vol)
    )

    if len(returns_arr) > 0:
        returns_arr[0] -= entry_cost

    for i in range(REBALANCE_DAYS, len(returns_arr), REBALANCE_DAYS):
        returns_arr[i] -= rebal_cost

    nav = np.cumprod(1.0 + returns_arr)
    nav = np.concatenate([[1.0], nav[:-1]])

    return returns_arr, nav, portfolio_returns.index


# --------------------------------------------------------------------------
# Main entry point
# --------------------------------------------------------------------------

def run_backtest() -> BacktestResult:
    """
    Run a full side-by-side backtest for Strategies A and B.
    Calls the strategy engines internally; never touches a live broker endpoint.
    """
    log.info("Backtest: starting Strategy A engine")
    snap_a = run_strategy_a()

    log.info("Backtest: starting Strategy B engine")
    snap_b = run_strategy_b()

    # Gather all symbols needed
    a_symbols = (
        {p.long_symbol for p in snap_a.pairs} |
        {p.short_symbol for p in snap_a.pairs}
    )
    b_symbols = {h.symbol for h in snap_b.holdings}

    alloc_a: dict[str, float] = {}
    for p in snap_a.pairs:
        alloc_a[p.long_symbol]  =  1.0 / max(len(snap_a.pairs), 1)
        alloc_a[p.short_symbol] = -1.0 / max(len(snap_a.pairs), 1)

    alloc_b: dict[str, float] = {h.symbol: h.weight for h in snap_b.holdings}

    log.info("Backtest: building state matrix (%d A-symbols, %d B-symbols)",
             len(a_symbols), len(b_symbols))
    matrix = build_state_matrix(a_symbols | b_symbols, alloc_a=alloc_a, alloc_b=alloc_b)

    nifty_returns = _load_nifty_returns()

    log.info("Backtest: simulating Strategy A")
    a_ret, a_nav, a_dates = _simulate_strategy_a(snap_a, matrix, nifty_returns)

    log.info("Backtest: simulating Strategy B")
    b_ret, b_nav, b_dates = _simulate_strategy_b(snap_b, matrix, nifty_returns)

    # Common date range for NAV chart
    if len(a_dates) > 0 and len(b_dates) > 0:
        common_dates = a_dates.intersection(b_dates)
    elif len(a_dates) > 0:
        common_dates = a_dates
    elif len(b_dates) > 0:
        common_dates = b_dates
    else:
        common_dates = pd.DatetimeIndex([])

    # Align Nifty to common dates
    if len(common_dates) > 0:
        nifty_aligned = nifty_returns.reindex(common_dates).fillna(0.0).values
        nifty_nav_arr = np.cumprod(1.0 + nifty_aligned)
        nifty_nav = np.concatenate([[1.0], nifty_nav_arr[:-1]])
    else:
        nifty_nav = np.array([1.0])
        nifty_aligned = np.array([0.0])

    # Align strategy NAVs to common_dates
    def _align_nav(nav_arr: np.ndarray, dates: pd.DatetimeIndex) -> np.ndarray:
        if len(nav_arr) == 0 or len(common_dates) == 0:
            return np.ones(len(common_dates))
        s = pd.Series(nav_arr, index=dates)
        return s.reindex(common_dates).ffill().fillna(1.0).values

    a_nav_aligned = _align_nav(a_nav, a_dates)
    b_nav_aligned = _align_nav(b_nav, b_dates)

    def _align_ret(ret_arr: np.ndarray, dates: pd.DatetimeIndex) -> np.ndarray:
        if len(ret_arr) == 0 or len(common_dates) == 0:
            return np.zeros(len(common_dates))
        s = pd.Series(ret_arr, index=dates)
        return s.reindex(common_dates).fillna(0.0).values

    a_ret_aligned = _align_ret(a_ret, a_dates)
    b_ret_aligned = _align_ret(b_ret, b_dates)
    nifty_ret_aligned = pd.Series(nifty_returns).reindex(common_dates).fillna(0.0).values if len(common_dates) > 0 else np.zeros(0)

    # Analytics
    strat_a_stats = build_stats(a_ret_aligned, a_nav_aligned, nifty_ret_aligned, is_market_neutral=True)
    strat_b_stats = build_stats(b_ret_aligned, b_nav_aligned, nifty_ret_aligned, is_market_neutral=False)

    # Downsample NAV for SSE payload (every NAV_SAMPLE_STEP days ≈ weekly)
    nav_points: list[NavPoint] = []
    indices = list(range(0, len(common_dates), NAV_SAMPLE_STEP))
    if len(common_dates) > 0 and (len(common_dates) - 1) not in indices:
        indices.append(len(common_dates) - 1)  # always include the last point

    for i in indices:
        nav_points.append(NavPoint(
            date=common_dates[i].strftime("%Y-%m-%d"),
            strat_a=round(float(a_nav_aligned[i]), 5),
            strat_b=round(float(b_nav_aligned[i]), 5),
            nifty=round(float(nifty_nav[i]) if i < len(nifty_nav) else 1.0, 5),
        ))

    start = common_dates[0].strftime("%Y-%m-%d") if len(common_dates) > 0 else ""
    end   = common_dates[-1].strftime("%Y-%m-%d") if len(common_dates) > 0 else ""

    log.info("Backtest complete: %d common dates | A IR=%.2f | B IR=%.2f",
             len(common_dates), strat_a_stats.information_ratio, strat_b_stats.information_ratio)

    return BacktestResult(
        strat_a=strat_a_stats,
        strat_b=strat_b_stats,
        nav=nav_points,
        start_date=start,
        end_date=end,
        n_days=len(common_dates),
        computed_at=datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
