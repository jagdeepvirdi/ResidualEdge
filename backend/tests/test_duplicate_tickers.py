"""One company, one ticker: migration 008 removes the second copies."""

import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

BACKEND = Path(__file__).parents[1]


@pytest.mark.skipif(not shutil.which("alembic"), reason="alembic not installed")
def test_wrong_ticker_is_retired_and_the_real_one_kept(tmp_path):
    db = tmp_path / "dup.db"
    env = os.environ | {"DATABASE_URL": f"sqlite:///{db.as_posix()}"}

    def alembic(target):
        subprocess.run(
            [shutil.which("alembic"), "upgrade", target],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
        )

    alembic("007")
    with sqlite3.connect(db) as conn:
        for symbol in ("VBL", "VARUNBEV"):
            conn.execute(
                "insert or replace into equities (symbol, name, yf_symbol, is_active)"
                " values (?, ?, 'VBL.NS', 1)",
                (symbol, symbol),
            )
            conn.execute(
                "insert into ohlcv_raw (symbol, trade_date, close, source)"
                " values (?, '2026-01-01', 1, 'yfinance')",
                (symbol,),
            )
    alembic("head")

    with sqlite3.connect(db) as conn:
        kept = conn.execute("select symbol from ohlcv_raw").fetchall()
        active = conn.execute(
            "select symbol, is_active, yf_symbol from equities"
            " where symbol in ('VBL', 'VARUNBEV') order by symbol"
        ).fetchall()
    assert kept == [("VBL",)]
    assert active == [("VARUNBEV", 0, None), ("VBL", 1, "VBL.NS")]


def test_no_retired_ticker_is_in_the_universe():
    import config

    assert not {"VARUNBEV", "JUBILANT", "UNITEDBRWR"} & set(config.NIFTY_500_UNIVERSE)
