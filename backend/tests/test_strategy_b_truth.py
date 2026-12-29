"""Strategy B must see every dividend, and the dashboard must say it failed its test."""

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

from db.models import corporate_actions, metadata
from strategy_b import features


def test_scoring_reads_dividends_from_corporate_actions(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'div.db'}")
    metadata.create_all(engine)
    today = date.today()
    with engine.begin() as conn:
        conn.execute(
            corporate_actions.insert(),
            [
                {
                    "symbol": "X",
                    "ex_date": ex,
                    "action_type": kind,
                    "amount": 5,
                    "source": "yfinance",
                }
                for ex, kind in (
                    (today - timedelta(days=30), "dividend"),
                    (today + timedelta(days=30), "dividend"),  # announced, not yet ex
                    (today - timedelta(days=60), "split"),
                )
            ],
        )
    monkeypatch.setattr(features, "get_engine", lambda: engine)
    series = features._load_dividend_series()
    engine.dispose()

    assert list(series) == ["X"]
    assert series["X"]["ex_date"].dt.date.tolist() == [today - timedelta(days=30)]
    assert series["X"]["amount_per_share"].tolist() == [5.0]


def test_dashboard_says_strategy_b_failed_its_backtest():
    panel = Path(__file__).parents[2] / "frontend/src/components/StrategyBPanel.tsx"
    source = panel.read_text(encoding="utf-8")
    assert 'title="Failed backtest"' in source
    assert "9.33%" in source and "13.13%" in source


def test_a_stock_with_no_dividends_does_not_crash_scoring():
    assert features._div_features("X", pd.DataFrame(), 100.0) == (0.0, 0.0, 0.0)
