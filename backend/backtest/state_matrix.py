"""
Backtest State Matrix — immutable MultiIndex DataFrame.

Structure
---------
Index  : DatetimeIndex (trade dates)
Columns: MultiIndex(level_0=symbol, level_1=field)
         field ∈ {close, volume, adj_factor, alloc_a, alloc_b}

"Immutable" contract: callers must not modify the returned DataFrame in-place.
Backtest simulations must work on .copy() slices.

Corporate-action adjustments are pre-applied (stored in adjusted_prices),
so no further ratio arithmetic is needed at simulation time.  The adj_factor
column is retained for audit / debugging only.
"""
import logging
from dataclasses import dataclass, field

import pandas as pd
from sqlalchemy import select

from db.connection import get_engine
from db.models import adjusted_prices

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class StateMatrix:
    """
    Immutable wrapper around the MultiIndex backtest DataFrame.
    Expose only read operations; callers must copy before mutating.
    """
    _df: pd.DataFrame = field(repr=False)
    symbols: tuple[str, ...]
    start_date: str
    end_date: str

    @property
    def df(self) -> pd.DataFrame:
        return self._df

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self._df.index  # type: ignore[return-value]

    def close(self, symbol: str) -> pd.Series:
        return self._df[(symbol, "close")].dropna()

    def volume(self, symbol: str) -> pd.Series:
        return self._df[(symbol, "volume")].dropna()

    def adj_factor(self, symbol: str) -> pd.Series:
        return self._df[(symbol, "adj_factor")].dropna()


def build_state_matrix(
    symbols: set[str],
    alloc_a: dict[str, float] | None = None,
    alloc_b: dict[str, float] | None = None,
) -> StateMatrix:
    """
    Load adjusted prices for the requested symbols from the DB and assemble
    the State Matrix.  alloc_a / alloc_b are static allocation weights baked
    in as constant columns (current strategy allocations).

    Missing symbols are silently excluded (no data → column absent).
    """
    if not symbols:
        return StateMatrix(
            _df=pd.DataFrame(),
            symbols=(),
            start_date="",
            end_date="",
        )

    with get_engine().connect() as conn:
        rows = conn.execute(
            select(
                adjusted_prices.c.symbol,
                adjusted_prices.c.trade_date,
                adjusted_prices.c.close_adj,
                adjusted_prices.c.volume_adj,
                adjusted_prices.c.adj_factor,
            )
            .where(adjusted_prices.c.symbol.in_(list(symbols)))
            .order_by(adjusted_prices.c.trade_date)
        ).fetchall()

    if not rows:
        log.warning("StateMatrix: no adjusted_prices data for symbols %s", symbols)
        return StateMatrix(_df=pd.DataFrame(), symbols=(), start_date="", end_date="")

    df_raw = pd.DataFrame(rows, columns=["symbol", "trade_date", "close_adj", "volume_adj", "adj_factor"])
    df_raw["trade_date"] = pd.to_datetime(df_raw["trade_date"])
    df_raw[["close_adj", "volume_adj", "adj_factor"]] = df_raw[["close_adj", "volume_adj", "adj_factor"]].apply(
        pd.to_numeric, errors="coerce"
    )

    # Build MultiIndex columns: (symbol, field)
    frames: dict[tuple[str, str], pd.Series] = {}
    present: list[str] = []

    for sym in symbols:
        sub = df_raw[df_raw["symbol"] == sym].set_index("trade_date").sort_index()
        if sub.empty:
            continue
        present.append(sym)
        frames[(sym, "close")]      = sub["close_adj"].rename((sym, "close"))
        frames[(sym, "volume")]     = sub["volume_adj"].rename((sym, "volume"))
        frames[(sym, "adj_factor")] = sub["adj_factor"].rename((sym, "adj_factor"))

    if not frames:
        return StateMatrix(_df=pd.DataFrame(), symbols=(), start_date="", end_date="")

    combined = pd.concat(frames.values(), axis=1)
    combined.columns = pd.MultiIndex.from_tuples(frames.keys())
    combined = combined.sort_index()

    # Bake static allocation columns
    alloc_a = alloc_a or {}
    alloc_b = alloc_b or {}
    for sym in present:
        combined[(sym, "alloc_a")] = alloc_a.get(sym, 0.0)
        combined[(sym, "alloc_b")] = alloc_b.get(sym, 0.0)

    start = combined.index.min().strftime("%Y-%m-%d")
    end   = combined.index.max().strftime("%Y-%m-%d")

    log.info("StateMatrix: %d symbols, %d dates (%s → %s)",
             len(present), len(combined), start, end)
    return StateMatrix(
        _df=combined,
        symbols=tuple(present),
        start_date=start,
        end_date=end,
    )
