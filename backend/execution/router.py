"""
Dual execution router.

  Route A → PaperMatcher  (Strategy A paper orders; also all orders when live disabled)
  Route B → Kite Connect  (Strategy B CNC delivery orders; only when live enabled)

Safety invariants — enforced at code level, not convention:
  1. Strategy B orders with product != CNC raise ValueError before any broker call.
  2. Strategy A orders are unconditionally sent to PaperMatcher.
  3. config.EXECUTION_LIVE_ORDERS_ENABLED = False (default) redirects ALL orders to
     PaperMatcher regardless of strategy — master kill switch.

kiteconnect is imported lazily inside _route_live() only. This means it is
never in the import graph of strategy_a.engine, and test_strategy_a_safety.py
can verify this with a sentinel patch.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

import config
from execution import halt
from execution.paper_matcher import get_paper_matcher

log = logging.getLogger(__name__)

StrategyLabel = Literal["A", "B"]
TransactionType = Literal["BUY", "SELL"]
ProductType = Literal["CNC", "MIS", "NRML"]


@dataclass
class OrderRequest:
    strategy: StrategyLabel
    symbol: str
    qty: int
    transaction_type: TransactionType
    product: ProductType = "CNC"
    price: float = 0.0  # 0 = market order
    tag: str = ""  # optional label written to order_log


@dataclass
class OrderResult:
    strategy: StrategyLabel
    symbol: str
    order_id: str
    routed_to: Literal["live_broker", "paper_matcher"]
    product: ProductType
    qty: int
    transaction_type: TransactionType
    status: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    error: str = ""


class TradingHalted(RuntimeError):
    """Raised when an order is refused because the kill switch is armed."""


def route_order(req: OrderRequest) -> OrderResult:
    """
    Validate and route an order to the correct execution venue.

    Raises:
        ValueError    — Strategy B order is not CNC, or qty/tx_type is invalid
        TradingHalted — the kill switch or circuit breaker is armed
    """
    _validate(req)

    state = halt.status()
    if state["armed"]:
        log.error(
            "[ROUTER] REFUSED (halted: %s) %s %s %s x%d",
            state["reason"],
            req.strategy,
            req.transaction_type,
            req.symbol,
            req.qty,
        )
        raise TradingHalted(f"Trading is halted: {state['reason']}")

    if not config.EXECUTION_LIVE_ORDERS_ENABLED:
        log.info(
            "[ROUTER] LIVE_ORDERS_ENABLED=False → paper: %s %s x%d",
            req.strategy,
            req.symbol,
            req.qty,
        )
        return _route_paper(req, reason="live_disabled")

    if req.strategy == "A":
        return _route_paper(req, reason="strategy_a")

    if req.strategy == "B":
        return _route_live(req)

    raise ValueError(f"Unknown strategy label: {req.strategy!r}")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _validate(req: OrderRequest) -> None:
    if req.strategy == "B" and req.product != "CNC":
        raise ValueError(
            f"Strategy B may only place CNC (delivery) orders. "
            f"Received product={req.product!r} for {req.symbol}. "
            f"Margin (MIS) and derivatives (NRML) products are not permitted."
        )
    if req.qty <= 0:
        raise ValueError(f"qty must be a positive integer, got {req.qty}")
    if req.transaction_type not in ("BUY", "SELL"):
        raise ValueError(
            f"transaction_type must be 'BUY' or 'SELL', got {req.transaction_type!r}"
        )


# ---------------------------------------------------------------------------
# Paper routing
# ---------------------------------------------------------------------------


def _route_paper(req: OrderRequest, reason: str) -> OrderResult:
    matcher = get_paper_matcher()
    oid = matcher.submit_order(
        symbol=req.symbol,
        qty=req.qty,
        transaction_type=req.transaction_type,
    )
    log.info(
        "[PAPER] %s %s x%d routed to paper_matcher  (reason=%s, oid=%s)",
        req.strategy,
        req.symbol,
        req.qty,
        reason,
        oid,
    )
    return OrderResult(
        strategy=req.strategy,
        symbol=req.symbol,
        order_id=oid,
        routed_to="paper_matcher",
        product=req.product,
        qty=req.qty,
        transaction_type=req.transaction_type,
        status="OPEN",
    )


# ---------------------------------------------------------------------------
# Live routing (Strategy B CNC only)
# ---------------------------------------------------------------------------


def _route_live(req: OrderRequest) -> OrderResult:
    """
    Place a real Zerodha CNC order via Kite Connect.
    Only reachable when strategy == "B" AND EXECUTION_LIVE_ORDERS_ENABLED == True.
    kiteconnect is imported here (lazy) to keep it out of the top-level import graph.
    """
    from execution.kite_client import get_kite  # lazy import — see module docstring

    kite = get_kite()

    try:
        order_id = kite.place_order(
            tradingsymbol=req.symbol,
            exchange=kite.EXCHANGE_NSE,
            transaction_type=(
                kite.TRANSACTION_TYPE_BUY
                if req.transaction_type == "BUY"
                else kite.TRANSACTION_TYPE_SELL
            ),
            quantity=req.qty,
            product=kite.PRODUCT_CNC,
            order_type=(
                kite.ORDER_TYPE_MARKET if req.price == 0 else kite.ORDER_TYPE_LIMIT
            ),
            price=req.price if req.price > 0 else None,
            tag=req.tag or f"RE_B_{req.symbol}",
            variety=kite.VARIETY_REGULAR,
        )
        log.info(
            "[LIVE] CNC order placed: %s x%d → order_id=%s",
            req.symbol,
            req.qty,
            order_id,
        )
        result = OrderResult(
            strategy=req.strategy,
            symbol=req.symbol,
            order_id=str(order_id),
            routed_to="live_broker",
            product="CNC",
            qty=req.qty,
            transaction_type=req.transaction_type,
            status="OPEN",
        )
        _notify_live_order(result, req.price)
        return result
    except Exception as exc:
        log.error("[LIVE] Order failed for %s: %s", req.symbol, exc)
        result = OrderResult(
            strategy=req.strategy,
            symbol=req.symbol,
            order_id="",
            routed_to="live_broker",
            product="CNC",
            qty=req.qty,
            transaction_type=req.transaction_type,
            status="REJECTED",
            error=str(exc),
        )
        _notify_live_order(result, req.price)
        return result


def _notify_live_order(result: OrderResult, price: float) -> None:
    """Fire-and-forget Telegram notification for Strategy B live orders."""
    try:
        from notifier import notify_strategy_b_order

        notify_strategy_b_order(
            symbol=result.symbol,
            qty=result.qty,
            transaction_type=result.transaction_type,
            price=price,
            order_id=result.order_id or "N/A",
            status=result.status,
        )
    except Exception as exc:
        log.warning("[ROUTER] Notification failed (non-fatal): %s", exc)
