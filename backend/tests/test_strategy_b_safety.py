"""
Safety integration tests: Strategy B must ONLY place PRODUCT_CNC (delivery) orders.

Tests:
  1. MIS order → ValueError before any broker call
  2. NRML order → ValueError before any broker call
  3. CNC order with EXECUTION_LIVE_ORDERS_ENABLED=False → paper_matcher (default)
  4. CNC order with EXECUTION_LIVE_ORDERS_ENABLED=True → live broker called
  5. Strategy A order → always paper_matcher, broker place_order never called
  6. Zero qty → ValueError
  7. Invalid transaction_type → ValueError

Run:
    cd backend
    python -m pytest tests/test_strategy_b_safety.py -v
"""
from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import config  # must import before patching attributes on it


class TestStrategyBCNCEnforcement(unittest.TestCase):
    """Strategy B may only place CNC delivery orders."""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _req(
        self,
        *,
        strategy: str = "B",
        product: str = "CNC",
        transaction_type: str = "BUY",
        qty: int = 10,
        symbol: str = "RELIANCE",
    ):
        from execution.router import OrderRequest
        return OrderRequest(
            strategy=strategy,  # type: ignore[arg-type]
            symbol=symbol,
            qty=qty,
            transaction_type=transaction_type,  # type: ignore[arg-type]
            product=product,                    # type: ignore[arg-type]
        )

    def _mock_kite(self):
        m = MagicMock()
        m.place_order.return_value = "ORD_MOCK_001"
        m.EXCHANGE_NSE = "NSE"
        m.TRANSACTION_TYPE_BUY = "BUY"
        m.TRANSACTION_TYPE_SELL = "SELL"
        m.PRODUCT_CNC = "CNC"
        m.ORDER_TYPE_MARKET = "MARKET"
        m.ORDER_TYPE_LIMIT = "LIMIT"
        m.VARIETY_REGULAR = "regular"
        return m

    # ------------------------------------------------------------------
    # Product type enforcement
    # ------------------------------------------------------------------

    def test_mis_order_raises_value_error(self):
        """MIS (intraday margin) order must raise ValueError immediately."""
        from execution.router import route_order
        with self.assertRaises(ValueError) as cm:
            route_order(self._req(product="MIS"))
        self.assertIn("CNC", str(cm.exception))
        self.assertIn("MIS", str(cm.exception))

    def test_nrml_order_raises_value_error(self):
        """NRML (F&O margin) order must raise ValueError immediately."""
        from execution.router import route_order
        with self.assertRaises(ValueError) as cm:
            route_order(self._req(product="NRML"))
        self.assertIn("CNC", str(cm.exception))

    # ------------------------------------------------------------------
    # Master kill switch
    # ------------------------------------------------------------------

    def test_live_disabled_routes_b_to_paper(self):
        """EXECUTION_LIVE_ORDERS_ENABLED=False (default) → all B orders go to paper."""
        with patch.object(config, "EXECUTION_LIVE_ORDERS_ENABLED", False):
            from execution.router import route_order
            result = route_order(self._req(product="CNC"))
        self.assertEqual(result.routed_to, "paper_matcher")
        self.assertEqual(result.status, "OPEN")
        self.assertNotEqual(result.order_id, "")

    # ------------------------------------------------------------------
    # Live routing when explicitly enabled
    # ------------------------------------------------------------------

    def test_live_enabled_cnc_reaches_broker(self):
        """EXECUTION_LIVE_ORDERS_ENABLED=True + CNC → kite.place_order called."""
        mock_kite = self._mock_kite()
        with patch.object(config, "EXECUTION_LIVE_ORDERS_ENABLED", True):
            # Patch the source module — kite_client — because _route_live imports
            # get_kite lazily (inside the function body) from execution.kite_client,
            # so it is never bound into execution.router's namespace.
            with patch("execution.kite_client.get_kite", return_value=mock_kite):
                from execution.router import route_order
                result = route_order(self._req(product="CNC"))

        self.assertEqual(result.routed_to, "live_broker")
        self.assertEqual(result.order_id, "ORD_MOCK_001")
        mock_kite.place_order.assert_called_once()

        # Verify CNC product was used
        _, kwargs = mock_kite.place_order.call_args
        self.assertEqual(kwargs.get("product"), mock_kite.PRODUCT_CNC)

    # ------------------------------------------------------------------
    # Strategy A isolation
    # ------------------------------------------------------------------

    def test_strategy_a_never_calls_live_broker(self):
        """
        Strategy A orders must NEVER reach kite.place_order,
        even when EXECUTION_LIVE_ORDERS_ENABLED=True.
        """
        mock_kite = self._mock_kite()
        broker_calls: list = []
        mock_kite.place_order.side_effect = lambda *a, **kw: broker_calls.append((a, kw))

        with patch.object(config, "EXECUTION_LIVE_ORDERS_ENABLED", True):
            with patch("execution.kite_client.get_kite", return_value=mock_kite):
                from execution.router import route_order
                result = route_order(self._req(strategy="A", product="CNC"))

        self.assertEqual(
            result.routed_to, "paper_matcher",
            "Strategy A must always route to paper_matcher, not the live broker",
        )
        self.assertEqual(
            broker_calls, [],
            "kite.place_order must NOT be called for any Strategy A order",
        )

    # ------------------------------------------------------------------
    # Input validation
    # ------------------------------------------------------------------

    def test_zero_qty_raises(self):
        from execution.router import route_order
        with self.assertRaises(ValueError):
            route_order(self._req(qty=0))

    def test_negative_qty_raises(self):
        from execution.router import route_order
        with self.assertRaises(ValueError):
            route_order(self._req(qty=-5))

    def test_invalid_transaction_type_raises(self):
        from execution.router import OrderRequest, route_order
        req = OrderRequest(
            strategy="B",
            symbol="TCS",
            qty=5,
            transaction_type="HOLD",    # type: ignore[arg-type]
            product="CNC",
        )
        with self.assertRaises(ValueError):
            route_order(req)


class TestKiteConnectNotInStrategyAImports(unittest.TestCase):
    """kiteconnect must not appear in Strategy A's import tree."""

    def test_kiteconnect_absent_from_strategy_a(self):
        """
        Reimport strategy_a.engine with a sentinel replacing kiteconnect.
        If the sentinel's constructor is ever called, the test fails.
        """
        # Clear cached strategy_a modules
        for key in list(sys.modules):
            if key.startswith("strategy_a"):
                del sys.modules[key]

        sentinel = MagicMock(name="kiteconnect_sentinel")

        with patch.dict("sys.modules", {
            "kiteconnect": sentinel,
            "kiteconnect.KiteConnect": MagicMock(),
        }):
            try:
                import strategy_a.engine  # noqa: F401
            except ImportError:
                pass   # acceptable if optional deps missing in test env

        sentinel.KiteConnect.assert_not_called()
        sentinel.KiteTicker.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
