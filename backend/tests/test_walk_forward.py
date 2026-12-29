"""Walk-forward backtest: no look-ahead, real trading frictions, honest accounting."""

from datetime import date

import pandas as pd
import pytest

from backtest import walk_forward as wf

DAYS = pd.bdate_range("2020-01-01", "2022-06-30")


def _prices(base: float, drift: float, symbol_days=DAYS) -> pd.DataFrame:
    close = pd.Series(
        [base * (1 + drift) ** i for i in range(len(symbol_days))], index=symbol_days
    )
    return pd.DataFrame(
        {
            "open": close * 1.001,
            "close": close,
            "adj_close": close,
            "volume": 100_000,
        }
    )


def _market(n: int = 8) -> wf.Market:
    prices = {f"S{i}": _prices(100 + 10 * i, 0.0002 * i) for i in range(n)}
    dividends = {
        f"S{i}": pd.DataFrame(
            {
                "ex_date": pd.to_datetime(["2020-06-15", "2021-06-15"]),
                "amount_per_share": [float(i), float(i)],
            }
        )
        for i in range(1, n)
    }
    return wf.Market(prices=prices, dividends=dividends, demergers={})


def _params(**kw) -> wf.Params:
    base = dict(start=date(2021, 1, 1), capital=100_000, top_n=4, max_weight=0.4)
    return wf.Params(**{**base, **kw})


def test_signal_days_are_the_last_friday_of_each_month():
    signals = wf.signal_days(pd.bdate_range("2021-01-01", "2021-02-28"))
    assert [d.date() for d in signals] == [date(2021, 1, 29), date(2021, 2, 26)]


def test_later_prices_do_not_change_earlier_results():
    cut = pd.Timestamp("2021-12-31")
    market, altered = _market(), _market()
    for df in altered.prices.values():
        df.loc[df.index > cut, ["open", "close", "adj_close"]] *= 3.0

    a = wf.simulate(market, _params())
    b = wf.simulate(altered, _params())

    assert a.trades and a.values.loc[:cut].equals(b.values.loc[:cut])
    assert [t for t in a.trades if t.day <= cut] == [
        t for t in b.trades if t.day <= cut
    ]


def test_orders_fill_at_the_next_open_in_whole_shares():
    market = _market()
    result = wf.simulate(market, _params())
    signals = set(wf.signal_days(DAYS))
    first = result.trades[0]
    previous = DAYS[DAYS.get_loc(first.day) - 1]

    assert previous in signals
    assert first.price == pytest.approx(
        market.prices[first.symbol].at[first.day, "open"]
    )
    assert all(isinstance(t.shares, int) and t.shares > 0 for t in result.trades)
    assert result.cash.min() >= -1e-6


def test_costs_and_demat_charge_reduce_the_result():
    free = wf.simulate(_market(), _params(costs=False, tax=False))
    paid = wf.simulate(_market(), _params(costs=True, tax=False))

    assert paid.values.iloc[-1] < free.values.iloc[-1]
    assert paid.charges > 0 and free.charges == 0
    assert (
        wf.order_charges(10_000, "sell", 1.0) - wf.order_charges(10_000, "buy", 1.0)
        > 10
    )  # demat charge applies to sells only


def test_high_volatility_blocks_buying():
    market = _market()
    swing = [1.1 if i % 2 else 0.9 for i in range(len(DAYS))]
    for df in market.prices.values():
        for col in ("open", "close", "adj_close"):
            df[col] *= swing

    assert wf.simulate(market, _params()).trades == []


def test_dividends_and_demergers_reach_the_holder_as_cash():
    market = _market()
    ex = pd.Timestamp("2021-06-15")
    plain = wf.simulate(market, _params(costs=False, tax=False))
    held = plain.positions_on(ex)
    paid = sum(shares * int(sym[1]) for sym, shares in held.items())
    assert held and plain.dividends >= paid > 0

    sym = next(iter(held))
    market.demergers = {sym: [ex]}
    df = market.prices[sym]
    prev_close = df.close.iloc[df.index.get_loc(ex) - 1]
    df.loc[ex:, ["open", "close"]] *= 0.6
    demerged = wf.simulate(market, _params(costs=False, tax=False))

    value_passed_on = held[sym] * (prev_close - df.at[ex, "open"])
    assert demerged.distributions == pytest.approx(value_passed_on)


@pytest.mark.parametrize(
    "short_gain, long_gain, expected",
    [
        (10_000, 0, 2_080),  # 20% plus 4% cess
        (0, 125_000, 0),  # inside the long-term exemption
        (0, 225_000, 13_000),  # 12.5% on the excess, plus cess
        (-50_000, 175_000, 0),  # short-term loss offsets long-term gain
        (10_000, -50_000, 2_080),  # long-term loss cannot offset short-term
    ],
)
def test_capital_gains_tax(short_gain, long_gain, expected):
    assert wf.capital_gains_tax(short_gain, long_gain) == pytest.approx(expected)


def test_bad_ticks_that_reverse_are_dropped():
    days = pd.bdate_range("2019-12-16", periods=6)
    close = pd.Series([130, 131, 13, 13.1, 132, 133], index=days, dtype=float)

    assert wf.drop_bad_ticks(close).tolist() == [130, 131, 132, 133]


def test_report_states_its_biases():
    market = _market()
    bench = _prices(200, 0.0003)["close"]
    report = wf.run(market, bench, _params())

    assert report["strategy"]["cagr_pct"] is not None
    assert report["benchmark"]["final_value_after_tax"] > 0
    assert report["by_year"]
    assert any("survivorship" in b.lower() for b in report["known_biases"])
    assert "PERFORMANCE" not in wf.format_activity(report)
    assert "cagr" not in wf.format_activity(report).lower()
