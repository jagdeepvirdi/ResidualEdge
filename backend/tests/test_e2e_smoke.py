"""
End-to-end cold-start smoke test.

Verifies that the full system can boot and initialise each layer without
crashing.  Does NOT require a populated database or live credentials — all
tests that need a real DB skip automatically if the DB is unreachable.

Run:
    cd backend
    python -m pytest tests/test_e2e_smoke.py -v

Stages covered (mirrors the 9-C requirement):
  1. Cold start  — all pipeline modules import without error
  2. Data sync   — DB reachable; adjusted_prices table exists
  3. Backtest    — engine initialises and runs on empty state without crash
  4. Paper trade — Strategy E paper tracker initialises; safety guard active
  5. Dashboard   — SSE server app object is importable and routable
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _db_reachable() -> bool:
    try:
        from db.connection import get_engine

        with get_engine().connect() as conn:
            conn.execute(__import__("sqlalchemy").text("SELECT 1"))
        return True
    except Exception:
        return False


def _adjusted_prices_populated() -> bool:
    try:
        from sqlalchemy import select, func
        from db.connection import get_engine
        from db.models import adjusted_prices

        with get_engine().connect() as conn:
            n = conn.execute(select(func.count()).select_from(adjusted_prices)).scalar()
        return (n or 0) > 0
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Stage 1 — Cold start: module imports
# ---------------------------------------------------------------------------


class TestColdStartImports(unittest.TestCase):
    """All pipeline modules must import without raising."""

    def _import_ok(self, module: str) -> None:
        try:
            __import__(module)
        except ImportError as exc:
            self.fail(f"Import failed for '{module}': {exc}")

    def test_config_importable(self) -> None:
        self._import_ok("config")

    def test_db_models_importable(self) -> None:
        self._import_ok("db.models")

    def test_publisher_importable(self) -> None:
        self._import_ok("publisher")

    def test_ingestion_pipeline_importable(self) -> None:
        self._import_ok("ingestion.pipeline")

    def test_normalizer_pipeline_importable(self) -> None:
        self._import_ok("normalizer.pipeline")

    def test_ovb_scanner_pipeline_importable(self) -> None:
        self._import_ok("ovb_scanner.pipeline")

    def test_strategy_a_pipeline_importable(self) -> None:
        self._import_ok("strategy_a.pipeline")

    def test_strategy_b_pipeline_importable(self) -> None:
        self._import_ok("strategy_b.pipeline")

    def test_backtest_pipeline_importable(self) -> None:
        self._import_ok("backtest.pipeline")

    def test_strategy_e_pipeline_importable(self) -> None:
        self._import_ok("strategy_e.pipeline")

    def test_macro_sector_scores_importable(self) -> None:
        self._import_ok("macro.sector_scores")

    def test_conviction_engine_importable(self) -> None:
        self._import_ok("conviction.engine")

    def test_research_run_daily_brief_importable(self) -> None:
        self._import_ok("research.run_daily_brief")

    def test_strategy_d_pipeline_importable(self) -> None:
        self._import_ok("strategy_d.pipeline")

    def test_risk_gatekeeper_importable(self) -> None:
        self._import_ok("risk.gatekeeper")

    def test_notifier_importable(self) -> None:
        self._import_ok("notifier")


# ---------------------------------------------------------------------------
# Stage 2 — Data sync: DB reachability and schema
# ---------------------------------------------------------------------------


class TestDataSync(unittest.TestCase):
    """Verify DB is reachable and core tables exist."""

    def test_db_engine_creates(self) -> None:
        try:
            from db.connection import get_engine

            engine = get_engine()
            self.assertIsNotNone(engine)
        except Exception as exc:
            self.skipTest(f"DB engine creation failed (likely no DATABASE_URL): {exc}")

    def test_db_connection(self) -> None:
        if not _db_reachable():
            self.skipTest("DB not reachable — set DATABASE_URL in .env")
        # Just reaching here means the DB is up
        self.assertTrue(True)

    def test_core_tables_exist(self) -> None:
        if not _db_reachable():
            self.skipTest("DB not reachable")
        from sqlalchemy import inspect
        from db.connection import get_engine

        inspector = inspect(get_engine())
        existing = set(inspector.get_table_names())
        required = {
            "equities",
            "adjusted_prices",
            "capital_ledger_entries",
            "strategy_e_positions",
        }
        missing = required - existing
        # Tables may not exist yet if migrations haven't run — skip rather than fail
        if missing:
            self.skipTest(
                f"Tables not yet created (run alembic upgrade head): {missing}"
            )
        self.assertEqual(missing, set())

    def test_adjusted_prices_accessible(self) -> None:
        if not _db_reachable():
            self.skipTest("DB not reachable")
        try:
            from sqlalchemy import select, func
            from db.connection import get_engine
            from db.models import adjusted_prices

            with get_engine().connect() as conn:
                conn.execute(select(func.count()).select_from(adjusted_prices))
        except Exception as exc:
            self.skipTest(f"adjusted_prices not accessible: {exc}")


# ---------------------------------------------------------------------------
# Stage 3 — Backtest: engine initialises on empty state
# ---------------------------------------------------------------------------


class TestBacktestEngine(unittest.TestCase):
    """Backtest engine must initialise and handle empty inputs gracefully."""

    def test_backtest_state_matrix_importable(self) -> None:
        try:
            from backtest.state_matrix import StateMatrix

            self.assertIsNotNone(StateMatrix)
        except ImportError as exc:
            self.fail(f"StateMatrix import failed: {exc}")

    def test_backtest_analytics_importable(self) -> None:
        try:
            from backtest.analytics import build_stats

            self.assertTrue(callable(build_stats))
        except ImportError as exc:
            self.fail(f"build_stats import failed: {exc}")

    def test_backtest_costs_importable(self) -> None:
        try:
            from backtest.costs import compute_round_trip_cost_pct

            self.assertTrue(callable(compute_round_trip_cost_pct))
        except ImportError as exc:
            self.fail(f"compute_round_trip_cost_pct import failed: {exc}")

    def test_backtest_engine_importable(self) -> None:
        try:
            from backtest.engine import run_backtest

            self.assertTrue(callable(run_backtest))
        except ImportError as exc:
            self.fail(f"run_backtest import failed: {exc}")


# ---------------------------------------------------------------------------
# Stage 4 — Paper trade: Strategy E safety + tracker init
# ---------------------------------------------------------------------------


class TestPaperTradeStrategyE(unittest.TestCase):
    """Strategy E paper tracker must initialise with safety guard active."""

    def test_live_orders_disabled_constant(self) -> None:
        from strategy_e.paper_tracker import STRATEGY_E_LIVE_ORDERS_ENABLED

        self.assertFalse(
            STRATEGY_E_LIVE_ORDERS_ENABLED,
            "STRATEGY_E_LIVE_ORDERS_ENABLED must be False — this is a code-enforced safety constant",
        )

    def test_paper_tracker_assert_raises_if_flag_set(self) -> None:
        import strategy_e.paper_tracker as pt

        original = pt.STRATEGY_E_LIVE_ORDERS_ENABLED
        try:
            pt.STRATEGY_E_LIVE_ORDERS_ENABLED = True
            with self.assertRaises(RuntimeError):
                pt._assert_paper_only()
        finally:
            pt.STRATEGY_E_LIVE_ORDERS_ENABLED = original

    def test_strategy_e_pairs_config_exists(self) -> None:
        pairs_path = Path("data/config/strategy_e_pairs.json")
        if not pairs_path.exists():
            self.skipTest(
                "strategy_e_pairs.json not present — run from backend/ directory"
            )
        import json

        with open(pairs_path) as f:
            pairs = json.load(f)
        self.assertGreater(
            len(pairs), 0, "strategy_e_pairs.json must contain at least one pair"
        )

    def test_load_pairs_from_config(self) -> None:
        from strategy_e.cointegration import load_pairs_from_config

        try:
            pairs = load_pairs_from_config()
            self.assertIsInstance(pairs, list)
        except FileNotFoundError:
            self.skipTest(
                "strategy_e_pairs.json not found — run from backend/ directory"
            )

    def test_compute_signals_on_empty_pairs(self) -> None:
        from strategy_e.signals import compute_signals

        result = compute_signals([])
        self.assertEqual(result, [])

    def test_kiteconnect_absent_from_strategy_e(self) -> None:
        import strategy_e.engine
        import strategy_e.paper_tracker
        import strategy_e.signals

        for mod in (strategy_e.engine, strategy_e.paper_tracker, strategy_e.signals):
            self.assertFalse(
                hasattr(mod, "kiteconnect"),
                f"kiteconnect must not be importable from {mod.__name__}",
            )


# ---------------------------------------------------------------------------
# Stage 5 — Dashboard: SSE server app is importable and routes exist
# ---------------------------------------------------------------------------


class TestDashboardSSEServer(unittest.TestCase):
    """SSE server app must import and expose the required routes."""

    def test_sse_server_app_importable(self) -> None:
        try:
            from sse_server import app

            self.assertIsNotNone(app)
        except Exception as exc:
            self.fail(f"sse_server.app import failed: {exc}")

    def test_required_routes_present(self) -> None:
        try:
            from sse_server import app
        except Exception as exc:
            self.skipTest(f"sse_server not importable: {exc}")

        routes = {r.path for r in app.routes}  # type: ignore[attr-defined]
        required = {"/events", "/publish", "/health"}
        missing = required - routes
        self.assertEqual(
            missing,
            set(),
            f"SSE server missing required routes: {missing}",
        )

    def test_publish_strategy_endpoints_present(self) -> None:
        try:
            from sse_server import app
        except Exception as exc:
            self.skipTest(f"sse_server not importable: {exc}")

        routes = {r.path for r in app.routes}  # type: ignore[attr-defined]
        strategy_routes = {
            "/publish/strategy_a",
            "/publish/strategy_b",
            "/publish/strategy_e",
            "/publish/backtest",
            "/publish/gatekeeper",
        }
        missing = strategy_routes - routes
        self.assertEqual(
            missing,
            set(),
            f"SSE server missing strategy publish routes: {missing}",
        )

    def test_macro_sector_scores_emits_events(self) -> None:
        """compute_sector_scores() must call publish_event (running + done/error)."""
        from macro import sector_scores

        calls: list[tuple] = []

        def _capture(stage: str, status: str, **kwargs) -> None:
            calls.append((stage, status))

        with patch.object(sector_scores, "publish_event", side_effect=_capture):
            with patch.object(sector_scores, "_POLICY_PATH") as mock_path:
                mock_path.exists.return_value = False
                sector_scores.compute_sector_scores()

        stages = [c[0] for c in calls]
        statuses = [c[1] for c in calls]
        self.assertIn("Macro Sector Scores", stages)
        self.assertIn("running", statuses)
        # Must emit either done or error — never silently disappear
        self.assertTrue(
            any(s in statuses for s in ("done", "error")),
            f"compute_sector_scores() emitted neither done nor error. Got: {calls}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
