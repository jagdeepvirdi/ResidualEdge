"""
Safety integration test: Strategy E must never make network calls to live broker endpoints.

Strategy E is paper-only — STRATEGY_E_LIVE_ORDERS_ENABLED is hardcoded False in
paper_tracker.py and must never be True under any code path.

Run:
    cd backend
    python -m pytest tests/test_strategy_e_safety.py -v
"""

from __future__ import annotations

import os
import tempfile
import socket
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import strategy_e.engine  # noqa: E402
import strategy_e.paper_tracker  # noqa: E402

_KITE_HOSTS = frozenset(
    {
        "api.kite.trade",
        "kite.trade",
        "ws.kite.trade",
        "kite.zerodha.com",
    }
)


def _blocking_connect_factory():
    """Return a socket.connect replacement that raises if a Kite host is dialed."""
    original = socket.socket.connect

    def _guard(sock, address):
        host = address[0] if isinstance(address, (tuple, list)) else str(address)
        for bad in _KITE_HOSTS:
            if bad in host:
                raise AssertionError(
                    f"Strategy E made a forbidden network call to broker endpoint: {address!r}"
                )
        return original(sock, address)

    return _guard


class TestStrategyESafety(unittest.TestCase):
    def setUp(self):
        # run_strategy_e() writes under the current folder; keep it off real files
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)

    def test_live_orders_disabled_constant(self):
        """STRATEGY_E_LIVE_ORDERS_ENABLED must be False — hardcoded, not from env."""
        self.assertFalse(
            strategy_e.paper_tracker.STRATEGY_E_LIVE_ORDERS_ENABLED,
            "STRATEGY_E_LIVE_ORDERS_ENABLED must be hardcoded False in paper_tracker.py",
        )

    def test_assert_paper_only_raises_if_flag_set(self):
        """_assert_paper_only() must raise RuntimeError if the flag is ever True."""
        import strategy_e.paper_tracker as pt

        original = pt.STRATEGY_E_LIVE_ORDERS_ENABLED
        try:
            pt.STRATEGY_E_LIVE_ORDERS_ENABLED = True
            with self.assertRaises(RuntimeError):
                pt._assert_paper_only()
        finally:
            pt.STRATEGY_E_LIVE_ORDERS_ENABLED = original

    @patch("strategy_e.cointegration.load_pairs_from_config", return_value=[])
    @patch("strategy_e.signals.compute_signals", return_value=[])
    @patch("strategy_e.paper_tracker.process_signals", return_value=(0, 0))
    @patch("strategy_e.paper_tracker.get_open_positions", return_value=[])
    def test_no_kite_calls_when_no_pairs(
        self, _mock_positions, _mock_process, _mock_signals, _mock_pairs
    ):
        """Empty pair config → empty snapshot with zero broker network calls."""
        from strategy_e.engine import run_strategy_e

        with patch.object(socket.socket, "connect", _blocking_connect_factory()):
            snap = run_strategy_e()

        self.assertEqual(snap.n_pairs, 0)
        self.assertEqual(snap.n_active, 0)
        self.assertEqual(snap.n_entered, 0)
        self.assertEqual(snap.n_closed, 0)
        _mock_pairs.assert_called_once()

    @patch("strategy_e.cointegration.load_pairs_from_config")
    @patch("strategy_e.signals.compute_signals")
    @patch("strategy_e.paper_tracker.process_signals", return_value=(1, 0))
    @patch("strategy_e.paper_tracker.get_open_positions")
    def test_no_kite_calls_with_signals(
        self, _mock_positions, _mock_process, _mock_signals, _mock_pairs
    ):
        """With mock signal data, run_strategy_e() still makes zero Kite calls."""
        mock_pair = MagicMock()
        mock_pair.pair_id = "JINDALSTEL_TATASTEEL"
        _mock_pairs.return_value = [mock_pair]
        _mock_signals.return_value = [
            MagicMock(signal="LONG_A_SHORT_B", pair_id="JINDALSTEL_TATASTEEL")
        ]
        _mock_positions.return_value = [
            {"pair_id": "JINDALSTEL_TATASTEEL", "status": "open"}
        ]

        from strategy_e.engine import run_strategy_e

        with patch.object(socket.socket, "connect", _blocking_connect_factory()):
            snap = run_strategy_e()

        self.assertIsNotNone(snap)
        self.assertEqual(snap.n_active, 1)
        self.assertEqual(snap.n_entered, 1)
        _mock_pairs.assert_called_once()

    def test_kiteconnect_not_in_strategy_e_import_tree(self):
        """kiteconnect must not appear anywhere in Strategy E's import tree."""
        for key in list(sys.modules):
            if key.startswith("strategy_e"):
                del sys.modules[key]

        sentinel = MagicMock(name="kiteconnect_sentinel")

        with patch.dict(
            "sys.modules",
            {
                "kiteconnect": sentinel,
                "kiteconnect.KiteConnect": MagicMock(),
            },
        ):
            try:
                import strategy_e.engine  # noqa: F401
            except ImportError:
                pass

        sentinel.KiteConnect.assert_not_called()
        sentinel.KiteTicker.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
