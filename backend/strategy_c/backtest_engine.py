"""
backtest_engine.py

Core 1-minute/5-minute intraday backtesting engine for Strategy C (JARVIS).
Includes realistic cost calculations, slippage scaling, and signal-ranked entry routing.
"""
from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, date, time
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple
import pandas as pd
import numpy as np

import config

log = logging.getLogger(__name__)

# Editable COSTS configuration block
COSTS = {
    "brokerage_pct": 0.0003,      # 0.03%
    "brokerage_flat": 20.0,       # Max ₹20 per trade
    "stt_sell_pct": 0.00025,      # 0.025% on sell side
    "exchange_txn_pct": 0.0000343,# 0.00343% (NSE transaction charges)
    "sebi_fee_pct": 0.000001,     # 0.0001%
    "gst_pct": 0.18,              # 18% GST on (brokerage + exchange txn)
    "stamp_duty_buy_pct": 0.00003,# 0.003% on buy side
    "min_ticks": 0.05,            # Min tick size in INR
    "k_slippage": 0.1,            # Slippage scaling factor for ATR
    "liquidity_multipliers": {
        1: 1.0,  # Tier 1 (Nifty 50)
        2: 1.5,  # Tier 2 (Next 50 / High Vol)
        3: 2.5,  # Tier 3 (Midcap subset)
    }
}

# Module-level cache for candle data to optimize Optuna sweeps
_CANDLE_CACHE: Dict[str, pd.DataFrame] = {}

class SymHistory:
    """Tracks sliding window statistics for a symbol to calculate indicators on the fly."""
    def __init__(self, window_size: int = 20):
        self.closes = deque(maxlen=window_size)
        self.volumes = deque(maxlen=window_size)
        self.highs = deque(maxlen=window_size)
        self.lows = deque(maxlen=window_size)
        self.cum_price_vol = 0.0
        self.cum_vol = 0.0

    def update(self, high: float, low: float, close: float, volume: float) -> None:
        self.highs.append(high)
        self.lows.append(low)
        self.closes.append(close)
        self.volumes.append(volume)
        
        self.cum_price_vol += close * volume
        self.cum_vol += volume

    def reset_daily(self) -> None:
        self.cum_price_vol = 0.0
        self.cum_vol = 0.0

    @property
    def vwap(self) -> float:
        if self.cum_vol <= 0.0:
            return 0.0
        return self.cum_price_vol / self.cum_vol

    @property
    def atr(self) -> float:
        if len(self.closes) < 2:
            return 0.0
        # Simple ATR proxy: rolling average of high-low range
        ranges = [h - l for h, l in zip(self.highs, self.lows)]
        return float(np.mean(ranges))

    @property
    def ema(self) -> float:
        if not self.closes:
            return 0.0
        # Calculate standard EMA on stored closes
        closes_arr = np.array(self.closes)
        span = len(closes_arr)
        alpha = 2.0 / (span + 1.0)
        ema_val = closes_arr[0]
        for val in closes_arr[1:]:
            ema_val = val * alpha + ema_val * (1.0 - alpha)
        return float(ema_val)


class RegimeTracker:
    """Tracks structural regime trends using index moving averages or standard deviation streaks."""
    def __init__(self, ema_fast: int = 20, ema_slow: int = 50):
        self.fast_tracker = SymHistory(window_size=ema_fast)
        self.slow_tracker = SymHistory(window_size=ema_slow)
        self.regime: str = "sideways" # bull | bear | sideways

    def update(self, close: float) -> None:
        self.fast_tracker.update(close, close, close, 1.0)
        self.slow_tracker.update(close, close, close, 1.0)
        
        fast = self.fast_tracker.ema
        slow = self.slow_tracker.ema
        
        if fast > slow * 1.002:
            self.regime = "bull"
        elif fast < slow * 0.998:
            self.regime = "bear"
        else:
            self.regime = "sideways"


class Position:
    """Represents an active or historical intraday trade."""
    def __init__(
        self, symbol: str, side: str, qty: int, entry_price: float, 
        stop_loss: float, target_price: float, entry_time: datetime,
        liquidity_tier: int
    ):
        self.symbol = symbol
        self.side = side # LONG | SHORT
        self.qty = qty
        self.entry_price = entry_price
        self.stop_loss = stop_loss
        self.target_price = target_price
        self.entry_time = entry_time
        self.exit_price: float | None = None
        self.exit_time: datetime | None = None
        self.exit_reason: str | None = None
        self.gross_pnl: float = 0.0
        self.net_pnl: float = 0.0
        self.total_costs: float = 0.0
        self.liquidity_tier = liquidity_tier


def compute_costs(entry_price: float, exit_price: float, qty: int, side: str) -> float:
    """Computes round-trip NSE transaction fees, brokerage, STT, and taxes."""
    # Entry costs
    entry_turnover = entry_price * qty
    entry_brokerage = min(entry_turnover * COSTS["brokerage_pct"], COSTS["brokerage_flat"])
    entry_exchange_txn = entry_turnover * COSTS["exchange_txn_pct"]
    entry_sebi = entry_turnover * COSTS["sebi_fee_pct"]
    entry_gst = (entry_brokerage + entry_exchange_txn) * COSTS["gst_pct"]
    entry_stamp = (entry_turnover * COSTS["stamp_duty_buy_pct"]) if side == "LONG" else 0.0
    entry_stt = (entry_turnover * COSTS["stt_sell_pct"]) if side == "SHORT" else 0.0
    
    total_entry_costs = entry_brokerage + entry_exchange_txn + entry_sebi + entry_gst + entry_stamp + entry_stt

    # Exit costs
    exit_turnover = exit_price * qty
    exit_brokerage = min(exit_turnover * COSTS["brokerage_pct"], COSTS["brokerage_flat"])
    exit_exchange_txn = exit_turnover * COSTS["exchange_txn_pct"]
    exit_sebi = exit_turnover * COSTS["sebi_fee_pct"]
    exit_gst = (exit_brokerage + exit_exchange_txn) * COSTS["gst_pct"]
    exit_stamp = (exit_turnover * COSTS["stamp_duty_buy_pct"]) if side == "SHORT" else 0.0
    exit_stt = (exit_turnover * COSTS["stt_sell_pct"]) if side == "LONG" else 0.0
    
    total_exit_costs = exit_brokerage + exit_exchange_txn + exit_sebi + exit_gst + exit_stamp + exit_stt

    return total_entry_costs + total_exit_costs


def get_slippage_offset(price: float, atr: float, liquidity_tier: int, enabled: bool) -> float:
    """Calculates slippage offset based on recent ATR and symbol liquidity tier."""
    if not enabled:
        return 0.0
    mult = COSTS["liquidity_multipliers"].get(liquidity_tier, 2.5)
    atr_val = atr if atr > 0.0 else price * 0.001
    offset = max(COSTS["min_ticks"], COSTS["k_slippage"] * atr_val) * mult
    return round(offset, 2)


# ---------------------------------------------------------------------------
# Load Data & Module Caching
# ---------------------------------------------------------------------------

def _load_data() -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Loads all stock candles into a cached DataFrame, mapping symbols to liquidity tiers."""
    global _CANDLE_CACHE
    combined_path = Path(config.STRATEGY_C_DATA_DIR) / "all_candles.csv"
    watchlist_path = Path(config.STRATEGY_C_DATA_DIR) / "v4_symbols_hybrid.json"

    if not combined_path.exists() or not watchlist_path.exists():
        log.warning("Stock data or watchlist files missing. Returning empty.")
        return pd.DataFrame(), {}

    cache_key = str(combined_path)
    if cache_key in _CANDLE_CACHE:
        df = _CANDLE_CACHE[cache_key]
    else:
        log.info("Loading all candles from CSV...")
        df = pd.read_csv(combined_path)
        # Parse datetime format
        df["dt"] = pd.to_datetime(df["timestamp"])
        df["date_str"] = df["dt"].dt.strftime("%Y-%m-%d")
        df["time_str"] = df["dt"].dt.strftime("%H:%M")
        _CANDLE_CACHE[cache_key] = df

    # Map symbols to tiers
    with open(watchlist_path, "r", encoding="utf-8") as f:
        wl = json.load(f)
    tiers = {item["symbol"].upper(): item["liquidity_tier"] for item in wl}
    
    return df, tiers


# ---------------------------------------------------------------------------
# Signal Indicators
# ---------------------------------------------------------------------------

def check_vwap_pullback(close: float, vwap: float, atr: float, regime: str) -> Tuple[str, float]:
    """Signal LONG if close pulls back near/below VWAP in bull regime, and vice versa."""
    if atr <= 0.0:
        return "NONE", 0.0
    dist = (close - vwap) / atr
    if regime == "bull" and -1.0 <= dist <= -0.1:
        return "LONG", abs(dist)
    if regime == "bear" and 0.1 <= dist <= 1.0:
        return "SHORT", abs(dist)
    return "NONE", 0.0

def check_ema_crossover(ema_val: float, close: float, atr: float, prev_close: float, prev_ema: float) -> Tuple[str, float]:
    """Crossover trigger signal."""
    if atr <= 0.0:
        return "NONE", 0.0
    # Bull crossover: price moves above EMA
    if prev_close <= prev_ema and close > ema_val:
        strength = (close - ema_val) / atr
        return "LONG", strength
    # Bear crossover: price moves below EMA
    if prev_close >= prev_ema and close < ema_val:
        strength = (ema_val - close) / atr
        return "SHORT", strength
    return "NONE", 0.0

def check_orb_breakout(close: float, orb_high: float, orb_low: float, atr: float, time_str: str) -> Tuple[str, float]:
    """Breakout past initial 9:15-9:45 ORB range."""
    # Active only post-ORB window (e.g. after 09:45)
    if time_str <= "09:45" or time_str >= "14:30" or atr <= 0.0:
        return "NONE", 0.0
    if close > orb_high:
        return "LONG", (close - orb_high) / atr
    if close < orb_low:
        return "SHORT", (orb_low - close) / atr
    return "NONE", 0.0

def check_range_fade(close: float, prev_high: float, prev_low: float, atr: float) -> Tuple[str, float]:
    """Fade price extremes looking for mean reversion."""
    if atr <= 0.0:
        return "NONE", 0.0
    # Overbought fade short
    if close > prev_high - 0.2 * atr:
        return "SHORT", (close - (prev_high - 0.2 * atr)) / atr
    # Oversold fade long
    if close < prev_low + 0.2 * atr:
        return "LONG", (((prev_low + 0.2 * atr) - close)) / atr
    return "NONE", 0.0


# ---------------------------------------------------------------------------
# Main Backtest Replay Loop
# ---------------------------------------------------------------------------

def run_backtest(
    params: Dict[str, Any], 
    date_subset: List[str] | None = None,
    progress_cb: Callable[[int, int], None] | None = None
) -> Dict[str, Any]:
    """
    Runs minute-by-minute backtest simulation on historical candles.
    """
    df, tiers = _load_data()
    if df.empty:
        return {"net_pnl": 0.0, "win_days_pct": 0.0, "total_trades": 0}

    # Filter dates
    if date_subset:
        df = df[df["date_str"].isin(date_subset)]
    
    unique_dates = sorted(df["date_str"].unique())
    if not unique_dates:
        return {"net_pnl": 0.0, "win_days_pct": 0.0, "total_trades": 0}

    # Extract backtest params
    entry_signal = params.get("entry_signal", "vwap_pullback") # vwap_pullback | ema_crossover | orb | range_fade
    max_sim = params.get("max_sim", 3)
    max_trades_per_day = params.get("max_trades_per_day", 5)
    stop_atr_mult = params.get("stop_atr_mult", 1.5)
    target_atr_mult = params.get("target_atr_mult", 2.5)
    daily_profit_lock_pct = params.get("daily_profit_lock_pct", 0.02) # 2% lock
    daily_loss_cap_pct = params.get("daily_loss_cap_pct", 0.015)     # 1.5% stop

    costs_enabled = params.get("costs_enabled", True)
    slippage_enabled = params.get("slippage_enabled", True)
    base_capital = params.get("base_capital", 100000.0)

    # Cointegration/Index setup for Regime Tracker
    index_df = df[df["symbol"] == "NIFTY MIDCAP 150"]
    stock_df = df[df["symbol"] != "NIFTY MIDCAP 150"]

    # Index values mapping
    index_map: Dict[str, Dict[str, float]] = {}
    for _, row in index_df.iterrows():
        d = row["date_str"]
        t = row["time_str"]
        if d not in index_map:
            index_map[d] = {}
        index_map[d][t] = float(row["close"])

    # Group stock data by date
    grouped_stocks = {d: group for d, group in stock_df.groupby("date_str")}

    # Trackers
    regime_tracker = RegimeTracker()
    histories: Dict[str, SymHistory] = {}
    
    all_closed_positions: List[Position] = []
    daily_pnl: Dict[str, float] = {}

    total_dates = len(unique_dates)
    
    for day_idx, d_str in enumerate(unique_dates):
        if progress_cb:
            progress_cb(day_idx + 1, total_dates)

        day_data = grouped_stocks.get(d_str)
        if day_data is None or day_data.empty:
            continue

        # Minutes in the day
        minutes = sorted(day_data["time_str"].unique())
        minute_groups = {t: m_group for t, m_group in day_data.groupby("time_str")}

        # Daily limits trackers
        daily_trades = 0
        daily_trades_per_symbol: Dict[str, int] = {}
        open_positions: List[Position] = []
        day_pnl = 0.0
        
        # Reset VWAP daily
        for hist in histories.values():
            hist.reset_daily()

        # ORB variables
        orb_ranges: Dict[str, Tuple[float, float]] = {} # symbol -> (low, high)

        for t_str in minutes:
            m_data = minute_groups.get(t_str)
            if m_data is None or m_data.empty:
                continue

            # Update Regime Tracker using index close
            idx_close = index_map.get(d_str, {}).get(t_str)
            if idx_close is not None:
                regime_tracker.update(idx_close)

            # Replay active positions first
            still_open = []
            for pos in open_positions:
                # Find current candle
                sym_row = m_data[m_data["symbol"] == pos.symbol]
                if sym_row.empty:
                    still_open.append(pos)
                    continue

                row = sym_row.iloc[0]
                h_val = float(row["high"])
                l_val = float(row["low"])
                c_val = float(row["close"])

                # Check stops & targets
                exit_triggered = False
                exit_price = c_val
                reason = "market_close"

                # Standard gap logic: stop hits first if candle engulfs both
                offset = get_slippage_offset(pos.entry_price, histories[pos.symbol].atr, pos.liquidity_tier, slippage_enabled)

                if pos.side == "LONG":
                    stop_level = pos.stop_loss - offset
                    target_level = pos.target_price - offset
                    
                    # Engulfs both -> Stop out
                    if l_val <= stop_level and h_val >= target_level:
                        exit_price = stop_level
                        reason = "stop_loss"
                        exit_triggered = True
                    elif l_val <= stop_level:
                        exit_price = stop_level
                        reason = "stop_loss"
                        exit_triggered = True
                    elif h_val >= target_level:
                        exit_price = target_level
                        reason = "target"
                        exit_triggered = True
                else: # SHORT
                    stop_level = pos.stop_loss + offset
                    target_level = pos.target_price + offset
                    
                    if h_val >= stop_level and l_val <= target_level:
                        exit_price = stop_level
                        reason = "stop_loss"
                        exit_triggered = True
                    elif h_val >= stop_level:
                        exit_price = stop_level
                        reason = "stop_loss"
                        exit_triggered = True
                    elif l_val <= target_level:
                        exit_price = target_level
                        reason = "target"
                        exit_triggered = True

                # End of day auto exit
                if not exit_triggered and t_str >= "15:25":
                    exit_price = c_val
                    reason = "market_close"
                    exit_triggered = True

                if exit_triggered:
                    # Settle position
                    pos.exit_price = exit_price
                    pos.exit_time = datetime.combine(datetime.strptime(d_str, "%Y-%m-%d").date(), datetime.strptime(t_str, "%H:%M").time())
                    pos.exit_reason = reason
                    
                    # Gross PnL
                    if pos.side == "LONG":
                        pos.gross_pnl = (exit_price - pos.entry_price) * pos.qty
                    else:
                        pos.gross_pnl = (pos.entry_price - exit_price) * pos.qty
                        
                    # Cost subtraction
                    if costs_enabled:
                        pos.total_costs = compute_costs(pos.entry_price, exit_price, pos.qty, pos.side)
                    pos.net_pnl = pos.gross_pnl - pos.total_costs
                    
                    day_pnl += pos.net_pnl
                    all_closed_positions.append(pos)
                else:
                    still_open.append(pos)

            open_positions = still_open

            # Check daily profit target/loss stops
            daily_capital_pnl_ratio = day_pnl / base_capital
            if daily_capital_pnl_ratio >= daily_profit_lock_pct or daily_capital_pnl_ratio <= -daily_loss_cap_pct:
                # Close all remaining positions at current market price
                for pos in open_positions:
                    sym_row = m_data[m_data["symbol"] == pos.symbol]
                    exit_price = sym_row.iloc[0]["close"] if not sym_row.empty else pos.entry_price
                    pos.exit_price = exit_price
                    pos.exit_time = datetime.combine(datetime.strptime(d_str, "%Y-%m-%d").date(), datetime.strptime(t_str, "%H:%M").time())
                    pos.exit_reason = "daily_target_stop"
                    if pos.side == "LONG":
                        pos.gross_pnl = (exit_price - pos.entry_price) * pos.qty
                    else:
                        pos.gross_pnl = (pos.entry_price - exit_price) * pos.qty
                    if costs_enabled:
                        pos.total_costs = compute_costs(pos.entry_price, exit_price, pos.qty, pos.side)
                    pos.net_pnl = pos.gross_pnl - pos.total_costs
                    day_pnl += pos.net_pnl
                    all_closed_positions.append(pos)
                open_positions = []
                break # Stop trading for the day

            # Generate new entries
            # Filter tickers that already traded or have active positions today
            candidate_signals: List[Tuple[str, str, float, float, float, float]] = [] # (symbol, side, strength, close, atr, prev_close)

            # Restrict new entry times
            if t_str >= "09:30" and t_str <= "14:30" and len(open_positions) < max_sim and daily_trades < max_trades_per_day:
                for _, row in m_data.iterrows():
                    sym = row["symbol"]
                    if sym == "NIFTY MIDCAP 150":
                        continue
                    if sym in open_positions or daily_trades_per_symbol.get(sym, 0) > 0:
                        continue

                    h_val = float(row["high"])
                    l_val = float(row["low"])
                    c_val = float(row["close"])
                    v_val = float(row["volume"])

                    # Update history
                    if sym not in histories:
                        histories[sym] = SymHistory(window_size=20)
                    
                    prev_close = histories[sym].closes[-1] if histories[sym].closes else c_val
                    prev_ema = histories[sym].ema
                    histories[sym].update(h_val, l_val, c_val, v_val)

                    # Update ORB range (09:15 to 09:45)
                    if t_str <= "09:45":
                        if sym not in orb_ranges:
                            orb_ranges[sym] = (l_val, h_val)
                        else:
                            orb_ranges[sym] = (min(orb_ranges[sym][0], l_val), max(orb_ranges[sym][1], h_val))

                    # Signal triggers
                    side, strength = "NONE", 0.0
                    atr_val = histories[sym].atr

                    if entry_signal == "vwap_pullback":
                        side, strength = check_vwap_pullback(c_val, histories[sym].vwap, atr_val, regime_tracker.regime)
                    elif entry_signal == "ema_crossover":
                        side, strength = check_ema_crossover(histories[sym].ema, c_val, atr_val, prev_close, prev_ema)
                    elif entry_signal == "orb" and sym in orb_ranges:
                        side, strength = check_orb_breakout(c_val, orb_ranges[sym][1], orb_ranges[sym][0], atr_val, t_str)
                    elif entry_signal == "range_fade":
                        side, strength = check_range_fade(c_val, histories[sym].highs[0], histories[sym].lows[0], atr_val)

                    if side != "NONE" and strength > 0.0:
                        candidate_signals.append((sym, side, strength, c_val, atr_val, prev_close))

            # Rank signals and execute strongest-first
            if candidate_signals:
                candidate_signals.sort(key=lambda x: x[2], reverse=True) # Sort by strength desc
                
                for sym, side, strength, c_val, atr_val, prev_close in candidate_signals:
                    if len(open_positions) >= max_sim or daily_trades >= max_trades_per_day:
                        break

                    tier = tiers.get(sym.upper(), 3)
                    offset = get_slippage_offset(c_val, atr_val, tier, slippage_enabled)
                    
                    # Apply adverse entry price slippage
                    entry_price = (c_val + offset) if side == "LONG" else (c_val - offset)
                    
                    # Stop / Target targets
                    stop_dist = max(0.5, atr_val * stop_atr_mult)
                    target_dist = max(1.0, atr_val * target_atr_mult)
                    
                    if side == "LONG":
                        stop_loss = entry_price - stop_dist
                        target_price = entry_price + target_dist
                    else:
                        stop_loss = entry_price + stop_dist
                        target_price = entry_price - target_dist

                    # Fixed position size capital limit per stock allocation
                    allotted_cap = base_capital / max_sim
                    qty = int(allotted_cap / entry_price)
                    if qty <= 0:
                        continue

                    # Open trade
                    pos = Position(
                        symbol=sym, side=side, qty=qty, entry_price=entry_price,
                        stop_loss=stop_loss, target_price=target_price,
                        entry_time=datetime.combine(datetime.strptime(d_str, "%Y-%m-%d").date(), datetime.strptime(t_str, "%H:%M").time()),
                        liquidity_tier=tier
                    )
                    
                    open_positions.append(pos)
                    daily_trades += 1
                    daily_trades_per_symbol[sym] = daily_trades_per_symbol.get(sym, 0) + 1

        daily_pnl[d_str] = day_pnl

    return _compute_metrics(all_closed_positions, daily_pnl, base_capital, unique_dates)


def _compute_metrics(
    positions: List[Position], 
    daily_pnls: Dict[str, float], 
    capital: float,
    all_dates: List[str]
) -> Dict[str, Any]:
    """Aggregates backtest results and metrics into a summary dictionary."""
    total_trades = len(positions)
    if total_trades == 0:
        return {
            "net_pnl": 0.0,
            "gross_pnl": 0.0,
            "total_costs": 0.0,
            "win_rate": 0.0,
            "win_days_pct": 0.0,
            "sharpe": 0.0,
            "profit_factor": 0.0,
            "max_drawdown": 0.0,
            "cost_drag_pct": 0.0,
            "total_trades": 0,
            "daily_pnl_map": {d: 0.0 for d in all_dates}
        }

    net_pnls = [p.net_pnl for p in positions]
    gross_pnls = [p.gross_pnl for p in positions]
    costs = [p.total_costs for p in positions]

    total_net = sum(net_pnls)
    total_gross = sum(gross_pnls)
    total_cost = sum(costs)

    win_trades = sum(1 for p in net_pnls if p > 0.0)
    win_rate = win_trades / total_trades

    # Daily metrics
    daily_vals = [daily_pnls.get(d, 0.0) for d in all_dates]
    win_days = sum(1 for v in daily_vals if v > 0.0)
    win_days_pct = (win_days / len(all_dates)) * 100.0 if all_dates else 0.0

    # Sharpe ratio of daily net P&L
    if len(daily_vals) > 1 and np.std(daily_vals) > 1e-6:
        sharpe = (np.mean(daily_vals) / np.std(daily_vals)) * np.sqrt(252)
    else:
        sharpe = 0.0

    # Profit factor
    gains = sum(p for p in net_pnls if p > 0.0)
    losses = abs(sum(p for p in net_pnls if p < 0.0))
    profit_factor = (gains / losses) if losses > 0.0 else gains

    # Drawdown calculation
    cum_pnl = np.cumsum(daily_vals)
    peak = -99999999.0
    max_dd = 0.0
    for val in cum_pnl:
        if val > peak:
            peak = val
        dd = peak - val
        if dd > max_dd:
            max_dd = dd
            
    max_dd_pct = (max_dd / capital) * 100.0 if capital > 0.0 else 0.0

    cost_drag_pct = (total_cost / total_gross * 100.0) if total_gross > 0.0 else 0.0

    return {
        "net_pnl": round(total_net, 2),
        "gross_pnl": round(total_gross, 2),
        "total_costs": round(total_cost, 2),
        "win_rate": round(win_rate, 4),
        "win_days_pct": round(win_days_pct, 2),
        "sharpe": round(sharpe, 4),
        "profit_factor": round(profit_factor, 2),
        "max_drawdown": round(max_dd_pct, 2),
        "cost_drag_pct": round(cost_drag_pct, 2),
        "total_trades": total_trades,
        "daily_pnl_map": daily_pnls
    }
