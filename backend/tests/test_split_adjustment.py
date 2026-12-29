"""Splits and bonuses must be applied exactly once."""

from datetime import date

import pytest
from sqlalchemy import create_engine, select

from db.models import adjusted_prices, corporate_actions, metadata, ohlcv_raw
from normalizer import corporate_actions as normalizer

BEFORE, EX_DATE = date(2022, 7, 27), date(2022, 7, 28)


def _adjusted_closes(monkeypatch, tmp_path, source, closes, action):
    engine = create_engine(f"sqlite:///{tmp_path / 'adj.db'}")
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            ohlcv_raw.insert(),
            [
                {
                    "symbol": "X",
                    "trade_date": d,
                    "open": c,
                    "high": c,
                    "low": c,
                    "close": c,
                    "volume": 1,
                    "source": source,
                }
                for d, c in zip((BEFORE, EX_DATE), closes)
            ],
        )
        conn.execute(
            corporate_actions.insert(),
            {
                "symbol": "X",
                "ex_date": EX_DATE,
                "source": "yfinance",
                "ratio": None,
                "amount": None,
                **action,
            },
        )
    monkeypatch.setattr(normalizer, "get_engine", lambda: engine)
    normalizer.compute_adjusted_prices(["X"])
    with engine.connect() as conn:
        rows = conn.execute(
            select(adjusted_prices.c.close_adj).order_by(adjusted_prices.c.trade_date)
        ).fetchall()
    engine.dispose()
    return [float(r.close_adj) for r in rows]


@pytest.mark.parametrize(
    "action",
    [
        {"action_type": "split", "ratio": 10},
        {"action_type": "bonus", "ratio": 1},
    ],
)
def test_yahoo_prices_are_not_adjusted_again(monkeypatch, tmp_path, action):
    closes = _adjusted_closes(monkeypatch, tmp_path, "yfinance", (95.0, 100.0), action)
    assert closes == [95.0, 100.0]


@pytest.mark.parametrize(
    "action, expected",
    [
        ({"action_type": "split", "ratio": 10}, 95.0),
        ({"action_type": "bonus", "ratio": 1}, 475.0),
    ],
)
def test_unadjusted_prices_are_still_adjusted(monkeypatch, tmp_path, action, expected):
    closes = _adjusted_closes(monkeypatch, tmp_path, "nse", (950.0, 100.0), action)
    assert closes == [expected, 100.0]


def test_dividends_still_apply_to_yahoo_prices(monkeypatch, tmp_path):
    action = {"action_type": "dividend", "amount": 5}
    closes = _adjusted_closes(monkeypatch, tmp_path, "yfinance", (100.0, 96.0), action)
    assert closes == [95.0, 96.0]
