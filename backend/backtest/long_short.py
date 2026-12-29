"""
Out-of-sample test of Strategy A (residual outliers) and Strategy E (pairs).

    python -m backtest.long_short [--out file.json]

Rules fixed before any result was seen:
- Signals at a day's close, filled at the next close.
- Notional Rs 10 lakh; at most Rs 10 lakh long and Rs 10 lakh short (one tenth
  per leg for A, one fifth of the gross per pair for E). Lot sizes are ignored.
- Futures costs for both legs, a monthly roll, 0.05% slippage per order, and tax
  at 31.2% on each financial year's profit after carried-forward losses.
- E: the live candidate list and filters, re-run each quarter on the previous
  504 days only; entry |z|>2, exit |z|<0.5, stop |z|>3.5.
- A: the live residual, z-score, pairing and beta gate, on the 200 most traded
  stocks of the day, grouped by NSE industry. It has no exit rule, so it holds
  the latest day's pairs.
- Daily moves over 30% are treated as data faults or demergers and ignored.

Limits: today's stock list (survivors only), no futures basis, and today's
industry labels and charge rates applied to every year.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import adjusted_prices, ohlcv_raw
from normalizer.corporate_actions import repair_yahoo_splice

CAPITAL = 1_000_000.0
START = pd.Timestamp("2019-01-01")
TAX_RATE = 0.30 * 1.04
STT_SELL, STAMP_BUY, EXCHANGE, SEBI = 0.0005, 0.00002, 0.0000183, 0.000001
BROKERAGE, GST, SLIPPAGE = 20.0, 0.18, 0.0005
ENTRY_Z, EXIT_Z, STOP_Z = 2.0, 0.5, 3.5
E_SLOTS, A_SLOTS, A_UNIVERSE = 5, 10, 200
SECOND_TICKERS = (
    "BSOFT EIHOTEL INDHOTEL NAUKRI IPCALAB JUBLPHARMA KPITTECH MAZDOCK NAVINFLUOR "
    "SONATSOFTW UNITEDBRWR VBL ZENSARTECH"
).split()


def order_cost(value: float, side: str) -> float:
    value = abs(value)
    fees = BROKERAGE + value * (EXCHANGE + SEBI)
    tax = value * (STT_SELL if side == "sell" else STAMP_BUY)
    return fees * (1 + GST) + tax + value * SLIPPAGE


def yearly_tax(profits: list[float]) -> list[float]:
    carried, due = 0.0, []
    for profit in profits:
        net = profit + carried
        due.append(max(net, 0.0) * TAX_RATE)
        carried = min(net, 0.0)
    return due


def clean_prices(prices: pd.DataFrame) -> pd.DataFrame:
    """Rebuild each series from its daily returns, dropping impossible ones."""
    returns = prices.pct_change(fill_method=None)
    returns = returns.where(returns.abs() <= 0.30, 0.0)
    first = prices.bfill().iloc[0]
    return ((1 + returns.fillna(0.0)).cumprod() * first).where(prices.notna())


class PairState:
    """+1 long the spread, -1 short it, 0 flat."""

    def __init__(self) -> None:
        self.side, self.stopped = 0, False

    def step(self, z: float) -> int:
        if self.stopped:
            self.stopped = abs(z) >= ENTRY_Z
        elif self.side == 0:
            if ENTRY_Z < abs(z) <= STOP_Z:
                self.side = -1 if z > 0 else 1
        elif abs(z) > STOP_Z:
            self.side, self.stopped = 0, True
        elif abs(z) < EXIT_Z:
            self.side = 0
        return self.side


class Book:
    """Positions in shares, keyed by trade; orders fill at the next mark."""

    def __init__(self, capital: float = CAPITAL) -> None:
        self.capital = capital
        self.held: dict[str, dict[str, float]] = {}
        self.pending: dict[str, dict[str, float]] = {}
        self.gross_pnl: dict[str, float] = {}
        self.costs: dict[str, float] = {}
        self.daily: dict[pd.Timestamp, float] = {}
        self.trades = 0
        self._last: pd.Series | None = None
        self._month = None

    def order(self, key: str, shares: dict[str, float]) -> None:
        self.pending[key] = shares

    def mark(self, day: pd.Timestamp, prices: pd.Series) -> None:
        total = 0.0
        for key, legs in self.held.items():
            for symbol, n in legs.items():
                move = prices[symbol] - self._last[symbol]
                if np.isfinite(move):
                    self.gross_pnl[key] = self.gross_pnl.get(key, 0.0) + n * move
                    total += n * move
        roll = self._month is not None and day.month != self._month
        if roll:
            for key, legs in self.held.items():
                for symbol, n in legs.items():
                    value = abs(n * prices[symbol])
                    if np.isfinite(value):
                        cost = order_cost(value, "sell") + order_cost(value, "buy")
                        total -= self._charge(key, cost)
        for key, target in self.pending.items():
            old = self.held.get(key, {})
            for symbol in set(old) | set(target):
                change = target.get(symbol, 0.0) - old.get(symbol, 0.0)
                if change and np.isfinite(prices[symbol]):
                    side = "buy" if change > 0 else "sell"
                    total -= self._charge(
                        key, order_cost(change * prices[symbol], side)
                    )
            if target:
                self.trades += not old
                self.held[key] = target
            else:
                self.held.pop(key, None)
        self.pending = {}
        self.daily[day] = total
        self._last, self._month = prices.ffill(), day.month

    def _charge(self, key: str, cost: float) -> float:
        self.costs[key] = self.costs.get(key, 0.0) + cost
        return cost


def run_pairs(prices: pd.DataFrame) -> Book:
    from statsmodels.tsa.stattools import coint

    from strategy_e import cointegration as co

    book, params, states = Book(), {}, {}
    chosen: list[str] = []
    quarter = None
    for i, day in enumerate(prices.index):
        if day < START:
            continue
        book.mark(day, prices.iloc[i])
        if (day.year, day.quarter) != quarter:
            quarter = (day.year, day.quarter)
            past = prices.loc[day - pd.Timedelta(days=504) : day]
            passed = []
            for a, b in co._SECTOR_CANDIDATE_PAIRS:
                if a not in past or b not in past:
                    continue
                both = past[[a, b]].dropna()
                if len(both) < 100:
                    continue
                x, y = both[a].to_numpy(), both[b].to_numpy()
                if coint(x, y)[1] > config.STRATEGY_E_COINT_PVALUE:
                    continue
                hedge = co._compute_hedge_ratio(x, y)
                half = co._compute_half_life(x - hedge * y)
                if not 5 <= half <= 60:
                    continue
                sharpe = co._compute_oos_sharpe(x, y, hedge, ENTRY_Z, half)
                if sharpe >= config.STRATEGY_E_MIN_SHARPE:
                    passed.append((sharpe, f"{a}_{b}", a, b, hedge, half))
            chosen = []
            for _, key, a, b, hedge, half in sorted(passed, reverse=True):
                chosen.append(key)
                if key not in book.held:  # open trades keep their own settings
                    params[key] = (a, b, hedge, max(20, int(half * 4)))
                    states.setdefault(key, PairState())
        live = chosen + [k for k in book.held if k not in chosen]
        for key in live:
            a, b, hedge, window = params[key]
            history = prices[[a, b]].iloc[max(0, i - window - 5) : i + 1].dropna()
            spread = (history[a] - hedge * history[b]).to_numpy()
            if len(spread) <= window:
                continue
            before = spread[-window - 1 : -1]
            if before.std() < 1e-9:
                continue
            was = states[key].side
            side = states[key].step((spread[-1] - before.mean()) / before.std())
            if side == was:
                continue
            if side == 0:
                book.order(key, {})
            elif len(set(book.held) | set(book.pending)) < E_SLOTS and key in chosen:
                pa, pb = prices[a].iloc[i], prices[b].iloc[i]
                units = side * (2 * CAPITAL / E_SLOTS) / (pa + abs(hedge) * pb)
                book.order(key, {a: units, b: -units * hedge})
            else:
                states[key].side = 0  # no free slot
    return book


def run_residual(
    prices: pd.DataFrame,
    traded_value: pd.DataFrame,
    nifty: pd.Series,
    sectors: dict[str, str],
) -> Book:
    from strategy_a.orthogonalization import _build_sector_factors, _ols_residual
    from strategy_a.portfolio import select_pairs_within_beta_limit
    from strategy_a.signals import Z_WINDOW, SignalState, generate_pairs

    window = config.STRATEGY_A_WINDOW_DAYS
    returns = prices.pct_change(fill_method=None)
    market = nifty.reindex(prices.index).pct_change(fill_method=None)
    liquidity = traded_value.rolling(63, min_periods=63).median()
    book = Book()
    for i, day in enumerate(prices.index):
        if day < START or i < window:
            continue
        book.mark(day, prices.iloc[i])
        span = returns.iloc[i - window + 1 : i + 1]
        complete = span.columns[span.notna().mean() > 0.95]
        top = liquidity.iloc[i].reindex(complete).dropna().nlargest(A_UNIVERSE).index
        names = [s for s in top if s in sectors]
        z0 = market.iloc[i - window + 1 : i + 1].to_numpy()
        factors = _build_sector_factors(span[names], z0, sectors, span.index)
        states = {}
        for symbol in names:
            r, z1 = span[symbol].to_numpy(), factors.get(sectors[symbol])
            x = np.column_stack([z0] if z1 is None else [z0, z1])
            ok = np.isfinite(r) & np.isfinite(x).all(axis=1)
            if ok.sum() < Z_WINDOW or not ok[-1]:
                continue
            residual, slopes = _ols_residual(r[ok], x[ok])
            recent = residual[-Z_WINDOW:]
            z = (recent[-1] - recent.mean()) / recent.std(ddof=1)
            states[symbol] = SignalState(symbol, sectors[symbol], z, float(slopes[0]))
        pairs = select_pairs_within_beta_limit(
            generate_pairs(list(states.values())), states
        )
        want = {
            f"{p.long_symbol}>{p.short_symbol}": (p.long_symbol, p.short_symbol)
            for p in pairs
        }
        for key in list(book.held):
            if key not in want:
                book.order(key, {})
        for key, (long, short) in want.items():
            if key not in book.held:
                leg = CAPITAL / A_SLOTS
                book.order(
                    key,
                    {
                        long: leg / prices[long].iloc[i],
                        short: -leg / prices[short].iloc[i],
                    },
                )
    return book


def evaluate(book: Book, nifty: pd.Series) -> dict:
    daily = pd.Series(book.daily)
    fiscal = daily.index.year + (daily.index.month > 3)
    by_year = daily.groupby(fiscal).sum()
    after = daily.copy()
    for year, tax in zip(by_year.index, yearly_tax(list(by_year))):
        after.loc[daily.index[fiscal == year][-1]] -= tax
    equity = CAPITAL + after.cumsum()
    returns = equity / equity.shift(1, fill_value=CAPITAL) - 1
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    growth = equity.iloc[-1] / CAPITAL
    cagr = growth ** (1 / years) - 1 if growth > 0 else -1.0
    calendar = (1 + returns).groupby(returns.index.year).prod() - 1
    rest = calendar.drop(calendar.idxmax())
    drawdown = float((1 - equity / equity.cummax().clip(lower=CAPITAL)).max())
    market = nifty.reindex(equity.index).pct_change(fill_method=None)
    both = pd.concat([returns, market], axis=1).dropna()
    beta = float(both.cov().iloc[0, 1] / both.iloc[:, 1].var())
    net = {k: v - book.costs.get(k, 0.0) for k, v in book.gross_pnl.items()}
    total = sum(net.values())
    top3 = sum(sorted(net.values(), reverse=True)[:3]) / total if total > 0 else None
    without_best = float((1 + rest).prod() ** (1 / len(rest)) - 1)
    marks = {
        "1 yearly return >= 10%": cagr >= 0.10,
        "2 positive in >= 6 of 8 years": int((calendar > 0).sum()) >= 6,
        "3 > 6.5% a year without best year": without_best > 0.065,
        "4 largest fall <= 15%": drawdown <= 0.15,
        "5 beta within 0.15": abs(beta) <= 0.15,
        "6 top 3 under 40% of profit": top3 is not None and top3 < 0.40,
        "7 at least 100 trades": book.trades >= 100,
    }
    return {
        "yearly_return_pct": round(cagr * 100, 2),
        "final_value": round(float(equity.iloc[-1])),
        "by_year_pct": {int(y): round(float(v) * 100, 1) for y, v in calendar.items()},
        "without_best_year_pct": round(without_best * 100, 2),
        "largest_fall_pct": round(drawdown * 100, 1),
        "beta": round(beta, 3),
        "top3_share_pct": None if top3 is None else round(top3 * 100, 1),
        "trades": book.trades,
        "profit_before_costs": round(sum(book.gross_pnl.values())),
        "costs": round(sum(book.costs.values())),
        "tax": round(float(daily.sum() - after.sum())),
        "marks": {k: bool(v) for k, v in marks.items()},
        "passed": all(marks.values()),
    }


def load_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cleaned adjusted closes, and traded value in rupees."""
    with get_engine().connect() as conn:
        adj = pd.DataFrame(
            conn.execute(
                select(
                    adjusted_prices.c.symbol,
                    adjusted_prices.c.trade_date,
                    adjusted_prices.c.close_adj,
                )
            ).fetchall(),
            columns=["symbol", "day", "close"],
        )
        raw = pd.DataFrame(
            conn.execute(
                select(
                    ohlcv_raw.c.symbol,
                    ohlcv_raw.c.trade_date,
                    ohlcv_raw.c.close,
                    ohlcv_raw.c.volume,
                )
            ).fetchall(),
            columns=["symbol", "day", "close", "volume"],
        )
    for frame in (adj, raw):
        frame["day"] = pd.to_datetime(frame["day"])
    value = {
        s: (lambda f: f["close"] * f["volume"])(
            repair_yahoo_splice(g.set_index("day").sort_index(), str(s))
        )
        for s, g in raw.dropna().groupby("symbol")
    }
    prices = adj.pivot(index="day", columns="symbol", values="close").sort_index()
    prices = prices.astype(float).drop(columns=SECOND_TICKERS, errors="ignore")
    return prices, pd.DataFrame(value).reindex(prices.index)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    prices, value = load_data()
    nifty = load_benchmark_index()
    # trading days only: the index calendar drops stray holiday rows
    prices = prices[prices.index.isin(nifty.index)]
    value = value.reindex(prices.index)
    cleaned = clean_prices(prices)
    listing = pd.read_csv(Path(__file__).parents[2] / "data" / "equity_universe.csv")
    sectors = dict(zip(listing["symbol"], listing["industry"]))

    report = {
        "run_date": date.today().isoformat(),
        "period": [str(START.date()), str(cleaned.index[-1].date())],
        "strategy_a": evaluate(run_residual(cleaned, value, nifty, sectors), nifty),
        "strategy_e": evaluate(run_pairs(cleaned), nifty),
    }
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)


def load_benchmark_index() -> pd.Series:
    import yfinance as yf

    from yf_session import get_session

    history = yf.Ticker("^NSEI", session=get_session()).history(
        start=config.DATA_START_DATE
    )
    if history.empty:
        raise RuntimeError("No Nifty 50 data")
    close = history["Close"]
    close.index = close.index.tz_localize(None).normalize()
    return close


if __name__ == "__main__":
    main()
