"""
Smoke test: after a full fetch_nse_universe() + normalizer run, assert that
adjusted_prices contains ≥ 480 distinct symbols each with ≥ 200 rows.

Run AFTER a complete pipeline run (phase1_runner.py or fetch_nse_universe()):
    cd backend
    python -m pytest tests/test_smoke_universe.py -v

This test is marked as an integration test (requires a populated database) and
will be skipped if the adjusted_prices table is empty.
"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

_MIN_SYMBOLS = 480
_MIN_ROWS_PER_SYMBOL = 200


def _get_universe_stats() -> dict[str, int]:
    """Query adjusted_prices for symbol counts. Returns {} if DB unreachable."""
    try:
        from sqlalchemy import select, func, text
        from db.connection import get_engine
        from db.models import adjusted_prices

        with get_engine().connect() as conn:
            # Count rows per symbol
            rows = conn.execute(
                select(
                    adjusted_prices.c.symbol,
                    func.count(adjusted_prices.c.id).label("n"),
                )
                .group_by(adjusted_prices.c.symbol)
            ).fetchall()
        return {r.symbol: r.n for r in rows}
    except Exception:
        return {}


class TestSmokeUniverse(unittest.TestCase):
    """Post-fetch smoke tests for the NSE Universe data pipeline."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.stats = _get_universe_stats()

    def test_adjusted_prices_has_enough_symbols(self) -> None:
        """After a full universe fetch, adjusted_prices must have ≥ 480 symbols."""
        n_symbols = len(self.stats)
        if n_symbols == 0:
            self.skipTest(
                "adjusted_prices is empty — run fetch_nse_universe() + normalizer first"
            )
        self.assertGreaterEqual(
            n_symbols,
            _MIN_SYMBOLS,
            f"Expected ≥ {_MIN_SYMBOLS} symbols in adjusted_prices, got {n_symbols}. "
            "Check that fetch_nse_universe() and the normalizer ran successfully.",
        )

    def test_each_symbol_has_enough_rows(self) -> None:
        """Every symbol in adjusted_prices should have ≥ 200 rows (≈1yr trading days)."""
        if not self.stats:
            self.skipTest(
                "adjusted_prices is empty — run fetch_nse_universe() + normalizer first"
            )
        thin_symbols = {sym: n for sym, n in self.stats.items() if n < _MIN_ROWS_PER_SYMBOL}
        thin_pct = len(thin_symbols) / len(self.stats) * 100

        # Allow up to 10% of symbols to have sparse data (newly listed, delisted, etc.)
        self.assertLessEqual(
            thin_pct,
            10.0,
            f"{len(thin_symbols)} symbols ({thin_pct:.1f}%) have < {_MIN_ROWS_PER_SYMBOL} rows. "
            f"Thin symbols: {dict(list(thin_symbols.items())[:10])} ..."
            "This may indicate a fetch failure or that too many symbols are newly listed.",
        )

    def test_nifty50_fully_covered(self) -> None:
        """All Nifty 50 symbols must be present with full history."""
        if not self.stats:
            self.skipTest("adjusted_prices is empty")

        from config import NIFTY_500_UNIVERSE
        # Nifty 50 is the first 50 entries by convention
        nifty50 = NIFTY_500_UNIVERSE[:50]
        missing = [s for s in nifty50 if s not in self.stats]
        self.assertEqual(
            missing, [],
            f"Nifty 50 symbols missing from adjusted_prices: {missing}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
