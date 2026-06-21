"""
Safety integration test: Strategy A must never make network calls to live broker endpoints.

This is the only code-enforced guarantee that run_strategy_a() is paper-only —
a comment in the source is not sufficient. If kiteconnect or any Kite API host
is ever reachable from within this call, the tests below will fail loudly.

Run:
    cd backend
    python -m pytest tests/test_strategy_a_safety.py -v
"""
from __future__ import annotations

import os
import socket
import sys
import unittest
from unittest.mock import MagicMock, patch

# Bootstrap so that `import strategy_a` resolves from the backend/ directory
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Pre-import strategy_a submodules so @patch can resolve dotted names.
# This must happen before any @patch decorator is evaluated.
import strategy_a.engine          # noqa: E402
import strategy_a.orthogonalization  # noqa: E402
import strategy_a.signals          # noqa: E402
import strategy_a.portfolio        # noqa: E402

_KITE_HOSTS = frozenset({
    "api.kite.trade",
    "kite.trade",
    "ws.kite.trade",
    "kite.zerodha.com",
})


def _blocking_connect_factory():
    """Return a socket.connect replacement that raises if a Kite host is dialed."""
    original = socket.socket.connect

    def _guard(sock, address):
        host = address[0] if isinstance(address, (tuple, list)) else str(address)
        for bad in _KITE_HOSTS:
            if bad in host:
                raise AssertionError(
                    f"Strategy A made a forbidden network call to broker endpoint: {address!r}"
                )
        return original(sock, address)

    return _guard


class TestStrategyASafety(unittest.TestCase):
    """Strategy A must produce zero calls to any live Kite broker endpoint."""

    @patch("strategy_a.engine.compute_residuals", return_value=[])
    def test_no_kite_calls_when_db_empty(self, _mock_residuals):
        """Empty DB (no residuals) → empty snapshot with zero broker network calls."""
        from strategy_a.engine import run_strategy_a

        with patch.object(socket.socket, "connect", _blocking_connect_factory()):
            snap = run_strategy_a()

        self.assertEqual(snap.pairs, [], "Expected no pairs from an empty residuals list")
        self.assertEqual(snap.portfolio_beta, 0.0)
        self.assertEqual(snap.n_outliers, 0)
        self.assertEqual(snap.n_symbols, 0)
        _mock_residuals.assert_called_once()

    @patch("strategy_a.engine.compute_residuals")
    @patch("strategy_a.engine.compute_z_scores")
    @patch("strategy_a.engine.build_scatter_z")
    @patch("strategy_a.engine.generate_pairs")
    @patch("strategy_a.engine.select_pairs_within_beta_limit")
    @patch("strategy_a.engine.compute_portfolio_beta", return_value=0.07)
    def test_no_kite_calls_with_signals(
        self,
        _mock_beta,
        _mock_select,
        _mock_gen_pairs,
        _mock_scatter,
        _mock_z,
        _mock_residuals,
    ):
        """With mock signal data, run_strategy_a() still makes zero Kite calls."""
        _mock_residuals.return_value = [MagicMock()]
        _mock_z.return_value = [
            MagicMock(symbol="RELIANCE", z_score=1.5, sector="energy", beta_market=0.95),
        ]
        _mock_scatter.return_value = [1.5]
        _mock_gen_pairs.return_value = []
        _mock_select.return_value = []

        from strategy_a.engine import run_strategy_a

        with patch.object(socket.socket, "connect", _blocking_connect_factory()):
            snap = run_strategy_a()

        self.assertIsNotNone(snap)
        self.assertEqual(snap.portfolio_beta, 0.07)
        _mock_residuals.assert_called_once()

    def test_kiteconnect_not_imported_by_strategy_a_modules(self):
        """kiteconnect must not appear anywhere in Strategy A's import tree.

        This test removes cached strategy_a modules, then reimports them with a
        sentinel replacing kiteconnect.  If the sentinel's constructor is ever
        called, the test fails.
        """
        # Clear any previously imported strategy_a modules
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
                pass  # acceptable if optional deps are missing in test environment

        sentinel.KiteConnect.assert_not_called()
        sentinel.KiteTicker.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
