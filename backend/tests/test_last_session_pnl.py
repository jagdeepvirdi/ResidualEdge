"""'Today's P&L' comes from real holdings and stored closes, or is absent."""

from __future__ import annotations

from datetime import date

from routes.portfolio import last_session_pnl

D1, D2 = date(2026, 6, 25), date(2026, 6, 26)


def test_uses_last_two_closes_times_quantity():
    result = last_session_pnl(
        [{"tkr": "AAA", "qty": 10}, {"tkr": "BBB", "qty": 2}],
        {"AAA": [(D2, 105.0), (D1, 100.0)], "BBB": [(D2, 190.0), (D1, 200.0)]},
    )

    assert result == {
        "pnl": 30.0,  # +50 - 20
        "pct": 2.14,  # 30 / (1000 + 400)
        "as_of": "2026-06-26",
        "missing": [],
    }


def test_stale_or_unpriced_holdings_are_reported_not_guessed():
    result = last_session_pnl(
        [{"tkr": "AAA", "qty": 1}, {"tkr": "OLD", "qty": 1}, {"tkr": "NEW", "qty": 1}],
        {"AAA": [(D2, 11.0), (D1, 10.0)], "OLD": [(D1, 9.0), (D1, 8.0)]},
    )

    assert result["pnl"] == 1.0
    assert result["missing"] == ["NEW", "OLD"]


def test_no_holdings_means_no_figure():
    assert last_session_pnl([], {})["pnl"] is None
