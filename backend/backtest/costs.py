"""
NSE transaction cost + slippage model for Strategy B (CNC delivery).

All rates are in config so the user can update them if SEBI/NSE changes them.
They are NOT hardcoded.

Rates as of FY 2024-25 (NSE equity delivery, CNC):
  STT:                    0.1 % on both buy and sell turnover
  Exchange txn charge:    0.00335 % per side (NSE)
  SEBI turnover fee:      0.0001 % per side
  Stamp duty:             0.015 % on buy side only
  GST (on non-STT):       18 % on (brokerage + exchange + SEBI fee)
  Brokerage:              configurable (default ₹0, zero-brokerage model)

Strategy A is paper-only; costs are modelled here for the backtest
but never trigger real order calls.
"""
import logging

import config

log = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Cost rates — sourced from config (env-var overridable)
# See config.py for defaults.
# --------------------------------------------------------------------------

def _rates() -> dict[str, float]:
    return {
        "stt_pct":      config.COST_STT_PCT,
        "exchange_pct": config.COST_EXCHANGE_PCT,
        "sebi_pct":     config.COST_SEBI_PCT,
        "stamp_pct":    config.COST_STAMP_PCT,
        "gst_rate":     config.COST_GST_RATE,
        "brokerage_rs": config.COST_BROKERAGE_RS,
        "slip_base":    config.COST_SLIPPAGE_BASE_PCT,
        "slip_min":     config.COST_SLIPPAGE_MIN_PCT,
        "slip_max":     config.COST_SLIPPAGE_MAX_PCT,
    }


def compute_round_trip_cost_pct(
    turnover: float,
    side: str = "buy_and_sell",
) -> float:
    """
    Return the total round-trip cost as a fraction of turnover for one leg.

    side: "buy_and_sell" (full round trip), "buy", or "sell"
    turnover is in ₹.
    """
    r = _rates()

    # STT
    stt = r["stt_pct"] / 100
    stt_cost = stt * (2 if side == "buy_and_sell" else 1)

    # Exchange + SEBI (both sides in round trip)
    sides = 2 if side == "buy_and_sell" else 1
    exchange = r["exchange_pct"] / 100 * sides
    sebi     = r["sebi_pct"]     / 100 * sides

    # Stamp duty: buy side only
    stamp = r["stamp_pct"] / 100 if side in ("buy_and_sell", "buy") else 0.0

    # Brokerage (per trade, not per side, as a fraction of turnover)
    brokerage_pct = r["brokerage_rs"] / turnover if turnover > 0 else 0.0
    brokerage_pct = min(brokerage_pct, 0.0003)  # cap at 0.03%

    # GST on brokerage + exchange + SEBI (not on STT or stamp)
    gst = r["gst_rate"] * (brokerage_pct + exchange + sebi)

    total = stt_cost + exchange + sebi + stamp + brokerage_pct + gst

    log.debug(
        "round_trip_cost: STT=%.4f%% exch=%.4f%% sebi=%.4f%% stamp=%.4f%% "
        "brok=%.4f%% gst=%.4f%% → total=%.4f%%",
        stt_cost * 100, exchange * 100, sebi * 100, stamp * 100,
        brokerage_pct * 100, gst * 100, total * 100,
    )
    return total


def compute_slippage_pct(
    median_30d_volume: float,
    current_volume: float,
) -> float:
    """
    Slippage as a fraction, scaled by inverse volume liquidity.

    Liquid large-caps (high volume) get ~SLIP_BASE.
    Illiquid mid/small-caps get up to SLIP_MAX.
    """
    r = _rates()
    base   = r["slip_base"] / 100
    lo     = r["slip_min"]  / 100
    hi     = r["slip_max"]  / 100

    if median_30d_volume > 0 and current_volume > 0:
        ratio = current_volume / median_30d_volume
        slip = base / max(ratio ** 0.5, 0.01)
    else:
        slip = base

    return float(min(max(slip, lo), hi))


def total_entry_cost_pct(
    turnover: float,
    median_30d_volume: float,
    current_volume: float,
) -> float:
    """
    One-way entry cost (buy leg) + slippage.
    Used to penalise portfolio NAV on rebalance days.
    """
    cost  = compute_round_trip_cost_pct(turnover, side="buy")
    slip  = compute_slippage_pct(median_30d_volume, current_volume)
    return cost + slip


def total_exit_cost_pct(
    turnover: float,
    median_30d_volume: float,
    current_volume: float,
) -> float:
    """
    One-way exit cost (sell leg) + slippage.
    """
    cost = compute_round_trip_cost_pct(turnover, side="sell")
    slip = compute_slippage_pct(median_30d_volume, current_volume)
    return cost + slip
