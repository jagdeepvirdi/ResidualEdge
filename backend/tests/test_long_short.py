"""The Strategy A and E backtest must not see the future and must charge its costs."""

import numpy as np
import pandas as pd
import pytest

from backtest import long_short as ls


def test_sale_pays_stt_and_purchase_pays_stamp():
    buy, sell = ls.order_cost(1_000_000, "buy"), ls.order_cost(1_000_000, "sell")
    assert sell - buy == pytest.approx(1_000_000 * (0.0005 - 0.00002))
    assert buy > 500  # slippage alone on ten lakh


def test_tax_carries_losses_forward():
    assert ls.yearly_tax([-100.0, 60.0, 100.0]) == pytest.approx(
        [0.0, 0.0, 60.0 * 0.312]
    )


def test_stop_closes_and_blocks_reentry_until_the_spread_calms():
    state, seen = ls.PairState(), []
    for z in (2.5, 3.6, 3.0, 1.0, -2.5, -0.1):
        seen.append(state.step(z))
    assert seen == [-1, 0, 0, 0, 1, 0]


def test_book_fills_at_the_next_close_not_the_signal_close():
    days = pd.date_range("2024-01-01", periods=3)
    prices = pd.DataFrame({"X": [100.0, 110.0, 121.0]}, index=days)
    book = ls.Book(capital=10_000.0)
    book.mark(days[0], prices.iloc[0])
    book.order("k", {"X": 10.0})  # decided on day 1
    book.mark(days[1], prices.iloc[1])  # filled at 110: no gain from 100
    book.mark(days[2], prices.iloc[2])

    assert book.gross_pnl == pytest.approx({"k": 110.0})
    assert book.trades == 1


def test_returns_that_can_only_be_data_faults_are_dropped():
    prices = pd.DataFrame({"X": [100.0, 25.0, 26.0]})
    assert np.allclose(ls.clean_prices(prices)["X"], [100.0, 100.0, 104.0])
