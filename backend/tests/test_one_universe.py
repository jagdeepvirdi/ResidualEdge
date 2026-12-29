"""The stock universe has one source: data/equity_universe.csv."""

import csv
import importlib.util
from datetime import date
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, select

import config
from db.models import equities, metadata, ohlcv_raw

ROOT = Path(__file__).parents[2]


def _symbols(name):
    with open(ROOT / "data" / name, encoding="utf-8") as fh:
        return [r["symbol"] for r in csv.DictReader(fh)]


def test_config_universe_is_the_csv():
    universe = config.NIFTY_500_UNIVERSE
    assert len(universe) == len(set(universe))
    assert set(universe) == set(_symbols("equity_universe.csv"))


def test_large_caps_stay_first():
    assert config.NIFTY_500_UNIVERSE[:3] == ["RELIANCE", "TCS", "HDFCBANK"]


def test_no_symbol_is_both_active_and_delisted():
    assert not set(_symbols("equity_universe.csv")) & set(
        _symbols("delisted_equities.csv")
    )


def test_migration_cleans_up_symbols(tmp_path):
    path = Path(__file__).parents[1] / "migrations/versions/007_one_universe.py"
    spec = importlib.util.spec_from_file_location("m007", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = create_engine(f"sqlite:///{tmp_path / 'mig.db'}")
    metadata.create_all(engine)
    with engine.begin() as conn:
        for sym, active in (("SEQUENT", True), ("GSPL", True), ("SUZLON", False)):
            conn.execute(
                equities.insert(),
                {"symbol": sym, "name": sym, "yf_symbol": "X", "is_active": active},
            )
            conn.execute(
                ohlcv_raw.insert(),
                {
                    "symbol": sym,
                    "trade_date": date(2026, 1, 1),
                    "open": 1,
                    "high": 1,
                    "low": 1,
                    "close": 1,
                    "volume": 1,
                    "source": "yfinance",
                },
            )
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        rows = {r.symbol: r for r in conn.execute(select(equities))}
        priced = sorted(r.symbol for r in conn.execute(select(ohlcv_raw.c.symbol)))
    engine.dispose()

    # Replaced: old record off, duplicate prices gone, successor ready to fetch.
    assert rows["SEQUENT"].is_active is False and rows["SEQUENT"].yf_symbol is None
    assert rows["VIYASH"].is_active is True
    assert rows["VIYASH"].yf_symbol == "VIYASH.NS"
    # Dead: off, but its history stays for backtests.
    assert rows["GSPL"].is_active is False
    assert rows["SUZLON"].is_active is True
    assert priced == ["GSPL", "SUZLON"]
