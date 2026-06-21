"""
Strategy E — Equity pairs trading cost model (NSE CNC delivery, FY 2024-25).

Both legs of a Strategy E pair are modelled as equity delivery (CNC) — the only
form of pairs trading legally available to retail investors on NSE (no short-selling
without existing holdings; paper simulation abstracts away this constraint).

Cost model rates match the existing COST_* config vars used by Strategy B / C.
"""
from __future__ import annotations

from dataclasses import dataclass

# NSE CNC delivery rates — FY 2024-25
_STT_PCT       = 0.001       # 0.1% per side
_EXCHANGE_PCT  = 0.0000335   # 0.00335% per side (NSE)
_SEBI_PCT      = 0.000001    # 0.0001% per side
_STAMP_BUY_PCT = 0.00015     # 0.015% on buy side only
_BROKERAGE     = 0.0         # ₹0 (Zerodha delivery)
_GST_RATE      = 0.18        # 18% on brokerage + exchange + SEBI (not on STT)
_SLIPPAGE_PCT  = 0.0003      # 3 bps per side (conservative for liquid large-cap pairs)


@dataclass
class LegCosts:
    brokerage:  float = 0.0
    stt:        float = 0.0
    exchange:   float = 0.0
    sebi_fee:   float = 0.0
    stamp_duty: float = 0.0
    gst:        float = 0.0
    slippage:   float = 0.0

    @property
    def total(self) -> float:
        return (self.brokerage + self.stt + self.exchange + self.sebi_fee
                + self.stamp_duty + self.gst + self.slippage)


@dataclass
class RoundTripCosts:
    entry: LegCosts
    exit:  LegCosts

    @property
    def total(self) -> float:
        return self.entry.total + self.exit.total


def compute_leg_costs(notional: float, is_buy: bool = True) -> LegCosts:
    """
    Cost breakdown for a single equity leg entry or exit.

    Args:
        notional: ₹ value of the position (qty × price).
        is_buy:   True for the long leg entry or short leg exit (buy side).
                  Stamp duty applies on buy side only.
    """
    brokerage = _BROKERAGE
    stt       = notional * _STT_PCT
    exchange  = notional * _EXCHANGE_PCT
    sebi_fee  = notional * _SEBI_PCT
    stamp     = (notional * _STAMP_BUY_PCT) if is_buy else 0.0
    gst       = (brokerage + exchange + sebi_fee) * _GST_RATE
    slippage  = notional * _SLIPPAGE_PCT
    return LegCosts(
        brokerage=round(brokerage, 4), stt=round(stt, 4),
        exchange=round(exchange, 4),   sebi_fee=round(sebi_fee, 6),
        stamp_duty=round(stamp, 4),    gst=round(gst, 4),
        slippage=round(slippage, 4),
    )


def compute_round_trip_costs(notional: float) -> RoundTripCosts:
    """Full entry + exit cost for one leg (buy-then-sell)."""
    return RoundTripCosts(
        entry=compute_leg_costs(notional, is_buy=True),
        exit=compute_leg_costs(notional, is_buy=False),
    )


def net_pnl(gross_pnl: float, notional: float, n_legs: int = 2) -> float:
    """
    Deduct round-trip costs from gross paper P&L.

    Args:
        gross_pnl: spread-based gross P&L in ₹.
        notional:  ₹ notional per leg.
        n_legs:    2 for a standard pair trade (long A + short B).
    """
    costs = sum(compute_round_trip_costs(notional).total for _ in range(n_legs))
    return gross_pnl - costs
