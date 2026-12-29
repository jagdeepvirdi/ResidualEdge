"""yfinance treats `end` as exclusive, so fetchers must pass the day after the last one wanted."""

from datetime import datetime
from pathlib import Path

import pytest

import config
from ingestion import dates


@pytest.mark.parametrize(
    "now_ist, configured, expected",
    [
        # After the close: today's bar is final, so it is included.
        ("2026-12-29 17:00", "", "2026-12-30"),
        # During the session: today's bar is partial, so stop at yesterday.
        ("2026-12-29 11:00", "", "2026-12-29"),
        # A configured end date is the last day wanted.
        ("2026-12-29 17:00", "2026-06-30", "2026-07-01"),
        # A configured end date cannot pull in a partial bar.
        ("2026-12-29 11:00", "2026-12-29", "2026-12-29"),
    ],
)
def test_yf_end_date(monkeypatch, now_ist, configured, expected):
    monkeypatch.setattr(config, "DATA_END_DATE", configured)
    now = datetime.fromisoformat(now_ist).replace(tzinfo=dates.IST)
    assert dates.yf_end_date(now) == expected


def test_converts_other_timezones_to_ist(monkeypatch):
    monkeypatch.setattr(config, "DATA_END_DATE", "")
    # 16:30 in Bangkok is 15:00 IST, before the close.
    now = datetime.fromisoformat("2026-12-29T16:30:00+07:00")
    assert dates.yf_end_date(now) == "2026-12-29"


@pytest.mark.parametrize("module", ["ohlcv_fetcher", "macro_fetcher"])
def test_fetchers_use_shared_end_date(module):
    source = (Path(__file__).parents[1] / "ingestion" / f"{module}.py").read_text(
        encoding="utf-8"
    )
    assert "yf_end_date()" in source
