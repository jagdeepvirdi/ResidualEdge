"""
In-memory virtual order matcher for Strategy A (paper trading only).

SAFETY GUARANTEE: this module never imports kiteconnect and never makes any
network calls to a broker endpoint. It is the exclusive execution venue for
all Strategy A orders. The router enforces this at runtime; this module
enforces it at the import level.

Usage:
    matcher = get_paper_matcher()
    oid = matcher.submit_order("RELIANCE", qty=10, transaction_type="BUY")
    matcher.process_tick("RELIANCE", last_price=2450.00)
    positions = matcher.get_positions()
"""
from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

log = logging.getLogger(__name__)

_SLIPPAGE_PCT = 0.03   # 3 bps per side


@dataclass
class PaperOrder:
    order_id: str
    symbol: str
    qty: int
    transaction_type: str   # "BUY" | "SELL"
    submitted_at: datetime
    status: str = "OPEN"    # OPEN | FILLED | REJECTED
    fill_price: float = 0.0
    filled_at: datetime | None = None


@dataclass
class PaperPosition:
    symbol: str
    qty: int                # net qty; positive = long
    avg_price: float
    realised_pnl: float = 0.0
    _last_price: float = field(init=False)

    def __post_init__(self) -> None:
        self._last_price = self.avg_price

    def set_last_price(self, price: float) -> None:
        self._last_price = price

    @property
    def unrealised_pnl(self) -> float:
        return (self._last_price - self.avg_price) * self.qty


class PaperMatcher:
    """Thread-safe in-memory order book and position ledger for Strategy A."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._orders: dict[str, PaperOrder] = {}
        self._positions: dict[str, PaperPosition] = {}

    def submit_order(self, symbol: str, qty: int, transaction_type: str) -> str:
        """
        Accept a virtual order. Returns the generated order_id.
        Raises ValueError for invalid inputs.
        """
        if transaction_type not in ("BUY", "SELL"):
            raise ValueError(
                f"transaction_type must be 'BUY' or 'SELL', got {transaction_type!r}"
            )
        if qty <= 0:
            raise ValueError(f"qty must be a positive integer, got {qty}")

        oid = str(uuid.uuid4())[:8]
        order = PaperOrder(
            order_id=oid,
            symbol=symbol,
            qty=qty,
            transaction_type=transaction_type,
            submitted_at=datetime.now(),
        )
        with self._lock:
            self._orders[oid] = order

        log.info(
            "[PAPER] Order submitted: %s %s x%d  (id=%s)",
            transaction_type, symbol, qty, oid,
        )
        return oid

    def process_tick(self, symbol: str, last_price: float) -> list[PaperOrder]:
        """
        Fill all OPEN orders for `symbol` at `last_price` ± slippage.
        Returns the list of newly-filled PaperOrders.
        """
        if last_price <= 0:
            return []

        newly_filled: list[PaperOrder] = []
        with self._lock:
            for order in self._orders.values():
                if order.symbol != symbol or order.status != "OPEN":
                    continue

                slip = _SLIPPAGE_PCT / 100.0
                fill_price = (
                    last_price * (1.0 + slip)
                    if order.transaction_type == "BUY"
                    else last_price * (1.0 - slip)
                )
                order.fill_price = round(fill_price, 4)
                order.filled_at  = datetime.now()
                order.status     = "FILLED"
                newly_filled.append(order)

                self._apply_fill(symbol, order.qty, fill_price, order.transaction_type)

            # Update last price for unrealised P&L
            if symbol in self._positions:
                self._positions[symbol].set_last_price(last_price)

        for o in newly_filled:
            log.info(
                "[PAPER] Filled: %s %s x%d @ ₹%.2f  (id=%s)",
                o.transaction_type, o.symbol, o.qty, o.fill_price, o.order_id,
            )
        return newly_filled

    def _apply_fill(
        self, symbol: str, qty: int, fill_price: float, tx_type: str
    ) -> None:
        """Update the position ledger after a fill. Assumes _lock is held."""
        signed_qty = qty if tx_type == "BUY" else -qty
        pos = self._positions.get(symbol)

        if pos is None:
            self._positions[symbol] = PaperPosition(
                symbol=symbol,
                qty=signed_qty,
                avg_price=fill_price,
            )
            return

        new_qty = pos.qty + signed_qty

        if new_qty == 0:
            # Fully flat — realise entire P&L
            pos.realised_pnl += (fill_price - pos.avg_price) * pos.qty
            pos.qty = 0
            pos.avg_price = 0.0
        elif (pos.qty > 0) == (signed_qty > 0):
            # Increasing position — update weighted average price
            total_cost = pos.avg_price * pos.qty + fill_price * signed_qty
            pos.avg_price = total_cost / new_qty
            pos.qty = new_qty
        else:
            # Partial close — keep avg_price; update qty only
            pos.qty = new_qty

    def get_positions(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "symbol":         p.symbol,
                    "qty":            p.qty,
                    "avg_price":      round(p.avg_price, 2),
                    "unrealised_pnl": round(p.unrealised_pnl, 2),
                    "realised_pnl":   round(p.realised_pnl, 2),
                }
                for p in self._positions.values()
                if p.qty != 0
            ]

    def get_order_history(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "order_id":         o.order_id,
                    "symbol":           o.symbol,
                    "qty":              o.qty,
                    "transaction_type": o.transaction_type,
                    "status":           o.status,
                    "fill_price":       o.fill_price,
                    "submitted_at":     o.submitted_at.isoformat(),
                    "filled_at":        o.filled_at.isoformat() if o.filled_at else None,
                }
                for o in self._orders.values()
            ]


_paper_matcher: PaperMatcher | None = None


def get_paper_matcher() -> PaperMatcher:
    """Return the module-level singleton PaperMatcher."""
    global _paper_matcher
    if _paper_matcher is None:
        _paper_matcher = PaperMatcher()
    return _paper_matcher
