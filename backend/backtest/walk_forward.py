"""
Walk-forward backtest of Strategy B, as a small account would have traded it.

On the last Friday of each month the live Elastic-Net scorer and weight caps are
run on data dated that day or earlier. Orders fill at the next session's open, in
whole shares, with statutory charges, demat charge, slippage and capital gains
tax. Nothing is tuned to the results.

Signals that exist only as of today (fundamentals, legend holdings, FII flows,
sector regime, market cap) are left out: using them would be look-ahead.

Backtest only. No broker calls.

    python -m backtest.walk_forward --check      # confirm it runs, no performance
    python -m backtest.walk_forward --out report.json
"""

import argparse
import json
import logging
import math
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import select

import config
from backtest.analytics import max_drawdown
from backtest.costs import compute_round_trip_cost_pct, compute_slippage_pct
from db.connection import get_engine
from db.models import corporate_actions, ohlcv_raw
from normalizer.corporate_actions import DEMERGER_EX_DATES, repair_yahoo_splice
from strategy_b.features import StockFeatures, _div_features, _price_features
from strategy_b.rebalancer import _enforce_weight_caps
from strategy_b.scorer import score_stocks

log = logging.getLogger(__name__)

BENCHMARK = "NIFTYBEES.NS"  # accumulating Nifty 50 ETF: close to total return
ETFS = {"GOLDBEES", "NIFTYBEES"}
MIN_HISTORY = 252
STCG_RATE, LTCG_RATE, LTCG_EXEMPT, CESS = 0.20, 0.125, 125_000.0, 1.04

KNOWN_BIASES = [
    "Survivorship: the universe is mostly today's index members, so companies "
    "that fell out or failed are largely missing. Results are optimistic.",
    "Prices are Yahoo's, split-adjusted to today, so whole-share limits are "
    "looser than they were at the time. Not cross-checked against NSE.",
    "A stock that stops trading is valued and sold at its last price.",
    "Today's tax and charge rates are applied to every year; losses are not "
    "carried forward.",
    "Only price, dividend and liquidity signals are tested, not the full live score.",
]


@dataclass
class Market:
    prices: dict[str, pd.DataFrame]  # open, close, adj_close, volume by date
    dividends: dict[str, pd.DataFrame]  # ex_date, amount_per_share
    demergers: dict[str, list[pd.Timestamp]]


@dataclass
class Params:
    start: date = date(2017, 1, 1)
    end: date | None = None
    capital: float = config.STRATEGY_B_CAPITAL
    monthly: float = 0.0  # top-up on the first session of each month
    top_n: int = config.STRATEGY_B_TOP_N
    max_weight: float = config.STRATEGY_B_MAX_WEIGHT
    vol_ceiling: float = config.RISK_VOL_THRESHOLD_DEFAULT
    dividend_tax: float = 0.0
    costs: bool = True
    tax: bool = True


@dataclass(frozen=True)
class Trade:
    day: pd.Timestamp
    symbol: str
    side: str
    shares: int
    price: float
    charges: float


@dataclass
class Lot:
    day: pd.Timestamp
    shares: int
    unit_cost: float


@dataclass
class Result:
    values: pd.Series
    cash: pd.Series
    flows: pd.Series
    trades: list[Trade] = field(default_factory=list)
    charges: float = 0.0
    taxes: float = 0.0
    dividends: float = 0.0
    distributions: float = 0.0
    pnl_by_symbol: dict[str, float] = field(default_factory=dict)
    final_after_tax: float = 0.0
    blocked: int = 0

    def positions_on(self, day: pd.Timestamp) -> dict[str, int]:
        held: dict[str, int] = {}
        for t in self.trades:
            if t.day < day:
                held[t.symbol] = held.get(t.symbol, 0) + (
                    t.shares if t.side == "buy" else -t.shares
                )
        return {s: n for s, n in held.items() if n > 0}


def signal_days(days: pd.DatetimeIndex) -> list[pd.Timestamp]:
    """Last session on or before the last Friday of each month (when live runs)."""
    out = []
    for period in days.to_period("M").unique():
        last = period.to_timestamp(how="end").normalize()
        friday = last - pd.Timedelta(days=(last.weekday() - 4) % 7)
        if friday > days[-1]:
            continue
        month = days[(days >= period.to_timestamp()) & (days <= friday)]
        if len(month):
            out.append(month[-1])
    return out


def order_charges(value: float, side: str, liquidity_ratio: float) -> float:
    """Statutory charges and slippage for one order; demat charge on sells."""
    pct = compute_round_trip_cost_pct(value, side=side) + compute_slippage_pct(
        1.0, liquidity_ratio
    )
    return value * pct + (config.COST_DP_CHARGE_RS if side == "sell" else 0.0)


def capital_gains_tax(short_gain: float, long_gain: float) -> float:
    """Tax for one financial year. A short-term loss offsets long-term gains."""
    if short_gain < 0:
        long_gain, short_gain = long_gain + short_gain, 0.0
    taxable_long = max(long_gain - LTCG_EXEMPT, 0.0)
    return (short_gain * STCG_RATE + taxable_long * LTCG_RATE) * CESS


def drop_bad_ticks(close: pd.Series) -> pd.Series:
    """Remove short runs priced far from both neighbours (Yahoo unit errors)."""
    close = close.dropna()
    median = close.rolling(11, center=True, min_periods=1).median()
    return close[(close / median).between(0.5, 2.0)]


def _features(market: Market, symbol: str, day: pd.Timestamp) -> StockFeatures | None:
    df = market.prices[symbol]
    hist = df.loc[:day]
    if len(hist) < MIN_HISTORY or hist.index[-1] != day:
        return None
    price = float(hist["close"].iloc[-1])
    _, momentum, vol = _price_features(hist["adj_close"].iloc[-MIN_HISTORY - 1 :])
    divs = market.dividends.get(symbol)
    if divs is None:
        divs = pd.DataFrame(columns=["ex_date", "amount_per_share"])
    else:
        divs = divs[divs["ex_date"] <= day]
    dy, dc, dg = (
        _div_features(symbol, divs, price, as_of=day.date())
        if len(divs)
        else (0.0, 0.0, 0.0)
    )
    traded = float((hist["close"].iloc[-30:] * hist["volume"].iloc[-30:]).mean())
    return StockFeatures(
        symbol=symbol,
        current_price=price,
        div_yield=dy,
        div_consistency=dc,
        div_growth=dg,
        log_mktcap=None,
        log_adtv=math.log(traded) if traded > 0 else None,
        momentum_1y=momentum,
        volatility_252d=vol,
    )


def _volatility_14d(market: Market, symbol: str, day: pd.Timestamp) -> float:
    window = config.RISK_VOL_WINDOW_DAYS
    closes = market.prices[symbol]["adj_close"].loc[:day].iloc[-window - 1 :]
    return float(closes.pct_change().std() * np.sqrt(252) * 100)


def _targets(market: Market, day: pd.Timestamp, p: Params) -> dict[str, float]:
    """Target weights using only data dated `day` or earlier."""
    features = [
        f
        for s in sorted(market.prices)
        if s not in ETFS and (f := _features(market, s, day)) is not None
    ]
    if not features:
        return {}
    top = sorted(score_stocks(features), key=lambda s: (-s.score, s.symbol))[: p.top_n]
    total = sum(s.score for s in top)
    raw = [s.score / total if total > 0 else 1 / len(top) for s in top]
    weights = _enforce_weight_caps(raw, [p.max_weight] * len(top))
    return {s.symbol: w for s, w in zip(top, weights)}


def simulate(market: Market, p: Params) -> Result:
    all_days = pd.DatetimeIndex(
        sorted(set().union(*(df.index for df in market.prices.values())))
    )
    # Drop stray holiday rows that only a few symbols carry.
    count = pd.Series(0, index=all_days)
    for df in market.prices.values():
        count.loc[df.index] += 1
    all_days = all_days[count >= count.rolling(20, min_periods=1).median() * 0.5]

    days = all_days[all_days >= pd.Timestamp(p.start)]
    if p.end:
        days = days[days <= pd.Timestamp(p.end)]
    signals = set(signal_days(all_days))

    result = Result(*(pd.Series(0.0, index=days) for _ in range(3)))
    cash = 0.0
    tax_due = 0.0  # paid at the next rebalance, after its sales
    lots: dict[str, list[Lot]] = {}
    last_close: dict[str, float] = {}
    gains = [0.0, 0.0]  # short, long for the current financial year
    pending: dict[str, int] | None = None
    prev: pd.Timestamp | None = None

    def held(sym: str) -> int:
        return sum(lot.shares for lot in lots.get(sym, []))

    def book(sym: str, amount: float) -> None:
        result.pnl_by_symbol[sym] = result.pnl_by_symbol.get(sym, 0.0) + amount

    def bar(sym: str, day: pd.Timestamp) -> tuple[float, float] | None:
        """(fill price, liquidity ratio) if the symbol trades that day."""
        df = market.prices[sym]
        if day not in df.index:
            return None
        row = df.loc[day]
        price = row["open"] if row["open"] > 0 else row["close"]
        # Liquidity as known before the open.
        volume = df["volume"].loc[:day].iloc[-31:-1]
        median = volume.median()
        ratio = float(volume.iloc[-1] / median) if median > 0 else 1.0
        return float(price), ratio

    def sell(sym: str, shares: int, day: pd.Timestamp) -> None:
        nonlocal cash
        quote = bar(sym, day)
        if quote is None:
            # Suspended or delisted: exit at the last known price.
            quote = (last_close[sym], 1.0)
        price, ratio = quote
        value = shares * price
        charges = order_charges(value, "sell", ratio) if p.costs else 0.0
        cash += value - charges
        result.charges += charges
        unit_net = (value - charges) / shares
        left = shares
        while left:
            lot = lots[sym][0]
            used = min(left, lot.shares)
            gain = used * (unit_net - lot.unit_cost)
            gains[(day - lot.day).days > 365] += gain
            book(sym, gain)
            lot.shares -= used
            left -= used
            if not lot.shares:
                lots[sym].pop(0)
        result.trades.append(Trade(day, sym, "sell", shares, price, charges))

    def buy(sym: str, shares: int, day: pd.Timestamp) -> None:
        nonlocal cash
        quote = bar(sym, day)
        if quote is None:
            return
        price, ratio = quote
        while shares > 0:
            value = shares * price
            charges = order_charges(value, "buy", ratio) if p.costs else 0.0
            if value + charges <= cash:
                break
            shares = min(shares - 1, int(cash // (price * 1.003)))
        if shares <= 0:
            return
        cash -= value + charges
        result.charges += charges
        lots.setdefault(sym, []).append(Lot(day, shares, (value + charges) / shares))
        last_close.setdefault(sym, price)
        result.trades.append(Trade(day, sym, "buy", shares, price, charges))

    for day in days:
        flow = 0.0
        if prev is None:
            flow = p.capital
        elif day.month != prev.month:
            flow = p.monthly
        cash += flow

        if prev is not None:
            # Indian financial year ends 31 March.
            if prev.month == 3 and day.month == 4:
                tax = capital_gains_tax(*gains) if p.tax else 0.0
                tax_due += tax
                result.taxes += tax
                gains[:] = [0.0, 0.0]

            for sym in [s for s in lots if held(s)]:
                divs = market.dividends.get(sym)
                if divs is not None:
                    due = divs[(divs["ex_date"] > prev) & (divs["ex_date"] <= day)]
                    amount = held(sym) * float(due["amount_per_share"].sum())
                    net = amount * (1 - p.dividend_tax)
                    cash += net
                    result.dividends += net
                    book(sym, net)
                for ex in market.demergers.get(sym, []):
                    if prev < ex <= day and (quote := bar(sym, day)):
                        value = held(sym) * max(last_close[sym] - quote[0], 0.0)
                        cash += value
                        result.distributions += value
                        book(sym, value)

        if pending is not None:
            for sym in sorted(set(pending) | set(lots)):
                if held(sym) > pending.get(sym, 0):
                    sell(sym, held(sym) - pending.get(sym, 0), day)
            cash, tax_due = cash - tax_due, 0.0
            for sym, target in pending.items():
                if target > held(sym):
                    buy(sym, target - held(sym), day)
            pending = None

        for sym in [s for s in lots if held(s)]:
            df = market.prices[sym]
            if day in df.index:
                last_close[sym] = float(df.at[day, "close"])
        value = cash - tax_due + sum(held(s) * last_close[s] for s in lots if held(s))
        result.values[day], result.cash[day], result.flows[day] = value, cash, flow

        if day in signals:
            weights = _targets(market, day, p)
            if weights:
                pending = {}
                for sym, weight in weights.items():
                    price = float(market.prices[sym].at[day, "close"])
                    target = int(value * weight // price)
                    if (
                        target > held(sym)
                        and _volatility_14d(market, sym, day) > p.vol_ceiling
                    ):
                        target = held(sym)  # volatility ceiling: no new buying
                        result.blocked += 1
                    pending[sym] = target
        prev = day

    # Value if everything were sold on the last day.
    final, open_gains = cash - tax_due, list(gains)
    for sym in [s for s in lots if held(s)]:
        value = held(sym) * last_close[sym]
        charges = order_charges(value, "sell", 1.0) if p.costs else 0.0
        final += value - charges
        for lot in lots[sym]:
            gain = lot.shares * ((value - charges) / held(sym) - lot.unit_cost)
            open_gains[(days[-1] - lot.day).days > 365] += gain
            book(sym, gain)
    final -= capital_gains_tax(*open_gains) if p.tax else 0.0
    result.final_after_tax = float(final)
    return result


def simulate_benchmark(close: pd.Series, flows: pd.Series, p: Params) -> Result:
    """The same money put into the index ETF and held."""
    price = close.reindex(flows.index.union(close.index)).ffill().reindex(flows.index)
    price = price.bfill()
    cash, units, lots = 0.0, 0, []
    result = Result(*(pd.Series(0.0, index=flows.index) for _ in range(3)))
    for day, flow in flows.items():
        cash += flow
        unit = float(price[day])
        n = int(cash // (unit * 1.002))
        if n:
            charges = order_charges(n * unit, "buy", 1.0) if p.costs else 0.0
            cash -= n * unit + charges
            units += n
            result.charges += charges
            lots.append(Lot(day, n, unit + charges / n))
        result.values[day], result.cash[day] = cash + units * unit, cash
        result.flows[day] = flow

    last_day, unit = flows.index[-1], float(price.iloc[-1])
    charges = order_charges(units * unit, "sell", 1.0) if p.costs and units else 0.0
    net_unit = unit - charges / units if units else unit
    gains = [0.0, 0.0]
    for lot in lots:
        gains[(last_day - lot.day).days > 365] += lot.shares * (
            net_unit - lot.unit_cost
        )
    tax = capital_gains_tax(*gains) if p.tax else 0.0
    result.final_after_tax = float(cash + units * unit - charges - tax)
    return result


def _returns(result: Result) -> pd.Series:
    """Daily time-weighted returns, so top-ups do not count as gains."""
    values, flows = result.values, result.flows
    out = (values - flows) / values.shift(1) - 1
    out.iloc[0] = values.iloc[0] / flows.iloc[0] - 1
    return out


def _stats(result: Result) -> dict:
    r = _returns(result)
    growth = (1 + r).cumprod()
    years = max((r.index[-1] - r.index[0]).days / 365.25, 1e-9)
    drawdown, _ = max_drawdown(np.concatenate([[1.0], growth.to_numpy()]))
    std = float(r.std())
    return {
        "cagr_pct": round((float(growth.iloc[-1]) ** (1 / years) - 1) * 100, 2),
        "max_drawdown_pct": round(drawdown * 100, 2),
        "volatility_pct": round(std * np.sqrt(252) * 100, 2),
        "sharpe_no_risk_free": round(float(r.mean() / std * np.sqrt(252)), 2)
        if std
        else 0.0,
        "invested": round(float(result.flows.sum()), 0),
        "final_value_after_tax": round(result.final_after_tax, 0),
    }


def run(market: Market, benchmark: pd.Series, p: Params) -> dict:
    strategy = simulate(market, p)
    index = simulate_benchmark(benchmark, strategy.flows, p)

    mine, theirs = _returns(strategy), _returns(index)
    by_year = []
    for year in sorted(set(mine.index.year)):
        a = float((1 + mine[mine.index.year == year]).prod() - 1) * 100
        b = float((1 + theirs[theirs.index.year == year]).prod() - 1) * 100
        by_year.append(
            {"year": int(year), "strategy_pct": round(a, 2), "nifty_pct": round(b, 2)}
        )

    # Concentration checks: is the edge one year or a few stocks?
    best = max(by_year, key=lambda y: y["strategy_pct"] - y["nifty_pct"])["year"]
    rest = [y for y in by_year if y["year"] != best]
    excess = math.prod(1 + y["strategy_pct"] / 100 for y in rest) - math.prod(
        1 + y["nifty_pct"] / 100 for y in rest
    )
    profit = sum(strategy.pnl_by_symbol.values())
    top3 = sum(sorted(strategy.pnl_by_symbol.values(), reverse=True)[:3])

    return {
        "period": [
            str(strategy.values.index[0].date()),
            str(strategy.values.index[-1].date()),
        ],
        "settings": {
            "capital": p.capital,
            "monthly_top_up": p.monthly,
            "top_n": p.top_n,
            "max_weight": p.max_weight,
            "volatility_ceiling_pct": p.vol_ceiling,
            "dividend_tax": p.dividend_tax,
        },
        "universe_size": len(set(market.prices) - ETFS),
        "activity": {
            "trading_days": len(strategy.values),
            "orders": len(strategy.trades),
            "symbols_traded": len({t.symbol for t in strategy.trades}),
            "buys_blocked_by_volatility": strategy.blocked,
            "average_cash_pct": round(
                float((strategy.cash / strategy.values).mean()) * 100, 1
            ),
        },
        "strategy": _stats(strategy),
        "benchmark": _stats(index),
        "by_year": by_year,
        "robustness": {
            "years_beating_nifty": sum(
                y["strategy_pct"] > y["nifty_pct"] for y in by_year
            ),
            "years": len(by_year),
            "best_year": best,
            "still_ahead_without_best_year": excess > 0,
            "top_3_stocks_share_of_profit_pct": round(top3 / profit * 100, 1)
            if profit > 0
            else None,
        },
        "costs_paid": round(strategy.charges, 0),
        "tax_paid": round(strategy.taxes, 0),
        "dividends_received": round(strategy.dividends, 0),
        "known_biases": KNOWN_BIASES,
    }


def format_activity(report: dict) -> str:
    """What happened, with nothing about how well it did."""
    lines = [
        f"period: {report['period'][0]} to {report['period'][1]}",
        f"universe: {report['universe_size']} symbols",
    ]
    lines += [f"{k}: {v}" for k, v in report["activity"].items()]
    return "\n".join(lines)


def load_market() -> Market:
    """Read raw prices and corporate actions; build total-return closes."""
    from db.models import adjusted_prices

    with get_engine().connect() as conn:
        raw = pd.DataFrame(
            conn.execute(
                select(
                    ohlcv_raw.c.symbol,
                    ohlcv_raw.c.trade_date,
                    ohlcv_raw.c.open,
                    ohlcv_raw.c.close,
                    ohlcv_raw.c.volume,
                )
            ).fetchall(),
            columns=["symbol", "day", "open", "close", "volume"],
        )
        adj = pd.DataFrame(
            conn.execute(
                select(
                    adjusted_prices.c.symbol,
                    adjusted_prices.c.trade_date,
                    adjusted_prices.c.close_adj,
                )
            ).fetchall(),
            columns=["symbol", "day", "adj_close"],
        )
        divs = pd.DataFrame(
            conn.execute(
                select(
                    corporate_actions.c.symbol,
                    corporate_actions.c.ex_date,
                    corporate_actions.c.amount,
                ).where(corporate_actions.c.action_type == "dividend")
            ).fetchall(),
            columns=["symbol", "ex_date", "amount_per_share"],
        )

    for frame in (raw, adj):
        frame["day"] = pd.to_datetime(frame["day"])
    data = raw.merge(adj, on=["symbol", "day"]).dropna(subset=["close", "adj_close"])
    data = data.astype(
        {"open": float, "close": float, "adj_close": float, "volume": float}
    )

    prices = {}
    for symbol, group in data.groupby("symbol"):
        frame = group.set_index("day").sort_index()[
            ["open", "close", "adj_close", "volume"]
        ]
        frame = repair_yahoo_splice(frame, str(symbol))
        prices[str(symbol)] = frame.loc[drop_bad_ticks(frame["close"]).index]

    divs["ex_date"] = pd.to_datetime(divs["ex_date"])
    divs["amount_per_share"] = divs["amount_per_share"].astype(float)
    dividends = {
        str(s): g[["ex_date", "amount_per_share"]].sort_values("ex_date")
        for s, g in divs.groupby("symbol")
    }
    demergers = {
        s: [pd.Timestamp(d) for d in days] for s, days in DEMERGER_EX_DATES.items()
    }
    return Market(prices=prices, dividends=dividends, demergers=demergers)


def load_benchmark(path: str | None = None) -> pd.Series:
    """Nifty 50 closes: a `date,close` CSV (e.g. Total Return index) or the ETF."""
    if path:
        frame = pd.read_csv(path, parse_dates=["date"])
        return frame.set_index("date")["close"].astype(float).sort_index()

    import yfinance as yf

    history = yf.Ticker(BENCHMARK).history(
        start=config.DATA_START_DATE, auto_adjust=False
    )
    if history.empty:
        raise RuntimeError(f"No data for benchmark {BENCHMARK}")
    close = history["Close"]
    close.index = close.index.tz_localize(None).normalize()
    return drop_bad_ticks(close)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--start", type=date.fromisoformat, default=Params.start)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--capital", type=float, default=Params.capital)
    parser.add_argument("--monthly", type=float, default=0.0)
    parser.add_argument("--dividend-tax", type=float, default=0.0, help="e.g. 0.3")
    parser.add_argument("--benchmark-csv", help="date,close columns")
    parser.add_argument("--out", help="write the full report as JSON")
    parser.add_argument(
        "--check", action="store_true", help="print activity only, no performance"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    params = Params(
        start=args.start,
        end=args.end,
        capital=args.capital,
        monthly=args.monthly,
        dividend_tax=args.dividend_tax,
    )
    report = run(load_market(), load_benchmark(args.benchmark_csv), params)

    if args.check:
        print(format_activity(report))
        return
    print(json.dumps(report, indent=2))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)


if __name__ == "__main__":
    main()
