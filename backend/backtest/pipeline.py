"""
Backtest pipeline runner: wraps the engine with pub/sub status events
and persists the run summary to the backtest_runs DB table.
"""
import json
import logging
from datetime import datetime, timezone

from db.connection import get_engine
from db.models import backtest_runs
from db.upsert import upsert_rows
from backtest.engine import BacktestResult, run_backtest
from publisher import publish_backtest_state, publish_event

log = logging.getLogger(__name__)

STAGE = "Backtest Engine"


def _persist(result: BacktestResult) -> None:
    now = datetime.now(tz=timezone.utc)
    rows = [
        {
            "run_date":          now.date(),
            "strategy":          "A",
            "ir":                result.strat_a.information_ratio,
            "max_dd":            result.strat_a.max_drawdown_pct,
            "max_dd_days":       result.strat_a.max_drawdown_days,
            "sharpe_30d":        result.strat_a.sharpe_30d,
            "alpha_vs_nifty":    result.strat_a.alpha_vs_nifty_pct,
            "n_days":            result.n_days,
            "nav_json":          json.dumps([{"date": p.date, "nav": p.strat_a} for p in result.nav]),
            "computed_at":       now,
        },
        {
            "run_date":          now.date(),
            "strategy":          "B",
            "ir":                result.strat_b.information_ratio,
            "max_dd":            result.strat_b.max_drawdown_pct,
            "max_dd_days":       result.strat_b.max_drawdown_days,
            "sharpe_30d":        result.strat_b.sharpe_30d,
            "alpha_vs_nifty":    result.strat_b.alpha_vs_nifty_pct,
            "n_days":            result.n_days,
            "nav_json":          json.dumps([{"date": p.date, "nav": p.strat_b} for p in result.nav]),
            "computed_at":       now,
        },
    ]
    with get_engine().begin() as conn:
        upsert_rows(
            conn, backtest_runs, rows,
            conflict_cols=["run_date", "strategy"],
            update_cols=["ir", "max_dd", "max_dd_days", "sharpe_30d",
                         "alpha_vs_nifty", "n_days", "nav_json", "computed_at"],
        )
    log.info("Backtest run persisted (%s → %s)", result.start_date, result.end_date)


def run_backtest_pipeline() -> None:
    """
    Run a full backtest cycle, persist results, and broadcast the dashboard payload.
    """
    publish_event(STAGE, "running", message="Strategy A + B simulation started")
    try:
        result = run_backtest()
        _persist(result)
        publish_backtest_state(result)
        publish_event(
            STAGE,
            "done",
            rows_processed=result.n_days,
            message=(
                f"A: IR={result.strat_a.information_ratio:.2f} "
                f"maxDD={result.strat_a.max_drawdown_pct:.1%} | "
                f"B: IR={result.strat_b.information_ratio:.2f} "
                f"maxDD={result.strat_b.max_drawdown_pct:.1%}"
            ),
        )
    except Exception as exc:
        log.exception("Backtest pipeline failed")
        publish_event(STAGE, "error", message=str(exc))
        raise
