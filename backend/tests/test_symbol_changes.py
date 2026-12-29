"""Renamed tickers are replaced everywhere, and a demerger is not read as a loss."""

import importlib.util
from datetime import date
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, select

import config
from db.models import adjusted_prices, equities, metadata, ohlcv_raw
from ingestion import equity_universe, ohlcv_fetcher
from normalizer import corporate_actions as normalizer

RENAMED = {"ZOMATO": "ETERNAL", "TATAMOTORS": "TMPV", "LTIM": "LTM"}


def _bars(symbol, days):
    return [
        {
            "symbol": symbol,
            "trade_date": d,
            "open": o,
            "high": o,
            "low": o,
            "close": c,
            "volume": 1,
            "source": "yfinance",
        }
        for d, o, c in days
    ]


def test_universe_uses_current_tickers():
    universe = config.NIFTY_500_UNIVERSE
    sample = {r["symbol"] for r in equity_universe._SAMPLE_ACTIVE}
    for old, new in RENAMED.items():
        assert old not in universe and old not in sample
        assert new in universe
        assert old not in ohlcv_fetcher._YF_SYMBOL_OVERRIDES
    for sym in (*RENAMED.values(), "TMCV"):
        assert universe.count(sym) == 1


def test_demerger_is_not_a_loss(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'demerger.db'}")
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            ohlcv_raw.insert(),
            _bars(
                "TMPV",
                [(date(2025, 10, 13), 679, 660), (date(2025, 10, 14), 400, 396)],
            ),
        )
    monkeypatch.setattr(normalizer, "get_engine", lambda: engine)
    normalizer.compute_adjusted_prices(["TMPV"])
    with engine.connect() as conn:
        before, after = [
            float(r.close_adj)
            for r in conn.execute(
                select(adjusted_prices.c.close_adj).order_by(
                    adjusted_prices.c.trade_date
                )
            )
        ]
    engine.dispose()
    assert before == pytest.approx(400)
    assert after == pytest.approx(396)


def test_migration_retires_old_symbols(tmp_path):
    path = Path(__file__).parents[1] / "migrations/versions/006_retire_renamed.py"
    spec = importlib.util.spec_from_file_location("m006", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = create_engine(f"sqlite:///{tmp_path / 'mig.db'}")
    metadata.create_all(engine)
    day = [(date(2026, 1, 1), 1, 1)]
    with engine.begin() as conn:
        for sym in ("ZOMATO", "ETERNAL"):
            conn.execute(
                equities.insert(),
                {"symbol": sym, "name": sym, "yf_symbol": "E.NS", "is_active": True},
            )
            conn.execute(ohlcv_raw.insert(), _bars(sym, day))
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        rows = {r.symbol: r for r in conn.execute(select(equities))}
        priced = [r.symbol for r in conn.execute(select(ohlcv_raw.c.symbol))]
    engine.dispose()

    assert rows["ZOMATO"].is_active is False and rows["ZOMATO"].yf_symbol is None
    assert rows["ETERNAL"].is_active is True
    assert priced == ["ETERNAL"]
