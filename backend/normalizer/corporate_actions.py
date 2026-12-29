"""
Backward-adjusted price computation.

Adjustment factors are applied backward from most-recent corporate action to oldest,
so current (post-action) prices are the baseline and all historical prices are scaled down.

Yahoo closes arrive already adjusted for splits and bonuses (not for dividends), so
those factors are applied only to rows from other sources.

    Split (ratio = new/old, e.g. 2.0 for 2:1):
        factor = 1 / ratio    → pre-split prices halved

    Bonus (ratio = bonus_shares/existing, e.g. 1.0 for 1:1):
        factor = 1 / (1 + ratio)  → pre-bonus prices scaled to new total

    Dividend D (INR) on ex-date when pre-ex close was P:
        factor = (P - D) / P   → pre-ex prices reduced by dividend yield
"""

import logging
from datetime import date, datetime, timezone

import pandas as pd
from sqlalchemy import select

from db.connection import get_engine
from db.models import adjusted_prices, corporate_actions, equities, ohlcv_raw
from db.upsert import upsert_rows

log = logging.getLogger(__name__)

# ohlcv_raw sources whose prices already reflect splits and bonuses.
SPLIT_ADJUSTED_SOURCES = ("yfinance",)

# Confirmed demerger ex-dates for which Yahoo leaves earlier prices unadjusted.
DEMERGER_EX_DATES: dict[str, tuple[date, ...]] = {"TMPV": (date(2025, 10, 14),)}


# Yahoo returns these unadjusted before 1 January of the split year and adjusted
# from then on. Each was checked against NSE, which shows no fall on that date.
# Value: (first adjusted date, factor the earlier prices are too high by).
UNADJUSTED_BEFORE: dict[str, tuple[date, float]] = {
    "CGCL": (date(2024, 1, 1), 4.0),
    "CONCOR": (date(2025, 1, 1), 1.25),
    "GPIL": (date(2024, 1, 1), 5.0),
    "MOTILALOFS": (date(2024, 1, 1), 4.0),
    "PARAS": (date(2025, 1, 1), 2.0),
    "TRENT": (date(2026, 1, 1), 1.5),
}


def repair_yahoo_splice(df: pd.DataFrame, sym: str) -> pd.DataFrame:
    """
    Put a date-indexed raw price frame on one split basis.

    Applied only while the false fall is present, so a corrected download from
    Yahoo is not adjusted a second time.
    """
    if sym not in UNADJUSTED_BEFORE:
        return df
    start, factor = UNADJUSTED_BEFORE[sym]
    before = df.index < pd.Timestamp(start)
    if not before.any() or before.all():
        return df
    jump = float(df.loc[~before, "close"].iloc[0]) / float(
        df.loc[before, "close"].iloc[-1]
    )
    if abs(jump * factor - 1) > 0.15:
        return df

    out = df.copy()
    for col in ("open", "high", "low", "close"):
        if col in out:
            out[col] = out[col].astype(float)
            out.loc[before, col] /= factor
    out["volume"] = out["volume"].astype(float)
    out.loc[before, "volume"] *= factor
    return out


def compute_adjusted_prices(symbols: list[str] | None = None) -> int:
    engine = get_engine()
    if symbols is None:
        with engine.connect() as conn:
            symbols = [
                r.symbol for r in conn.execute(select(equities.c.symbol)).fetchall()
            ]

    total = 0
    for sym in symbols:
        n = _adjust_symbol(sym)
        total += n
    log.info("compute_adjusted_prices: %d rows across %d symbols", total, len(symbols))
    return total


def _adjust_symbol(sym: str) -> int:
    engine = get_engine()
    now = datetime.now(tz=timezone.utc)

    with engine.connect() as conn:
        raw = conn.execute(
            select(ohlcv_raw)
            .where(ohlcv_raw.c.symbol == sym)
            .order_by(ohlcv_raw.c.trade_date)
        ).fetchall()
        if not raw:
            return 0

        cas = conn.execute(
            select(corporate_actions)
            .where(corporate_actions.c.symbol == sym)
            .order_by(corporate_actions.c.ex_date.desc())
        ).fetchall()

    df = pd.DataFrame([r._asdict() for r in raw])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df = df.set_index("trade_date").sort_index()
    df = repair_yahoo_splice(df, sym)
    df["adj_factor"] = 1.0
    needs_split_adj = ~df["source"].isin(SPLIT_ADJUSTED_SOURCES)

    for ca in cas:
        ex_ts = pd.Timestamp(ca.ex_date)
        mask = df.index < ex_ts

        if ca.action_type == "split":
            if ca.ratio and ca.ratio > 0:
                df.loc[mask & needs_split_adj, "adj_factor"] *= 1.0 / float(ca.ratio)

        elif ca.action_type == "bonus":
            if ca.ratio and ca.ratio > 0:
                df.loc[mask & needs_split_adj, "adj_factor"] *= 1.0 / (
                    1.0 + float(ca.ratio)
                )

        elif ca.action_type == "dividend":
            pre = df[mask]["close"]
            if len(pre) > 0 and ca.amount and ca.amount > 0:
                pre_ex_close = float(pre.iloc[-1])
                if pre_ex_close > 0:
                    factor = (pre_ex_close - float(ca.amount)) / pre_ex_close
                    if 0 < factor < 1:
                        df.loc[mask, "adj_factor"] *= factor

    # The ex-date open is the market's price without the demerged business.
    for ex_date in DEMERGER_EX_DATES.get(sym, ()):
        ex_ts = pd.Timestamp(ex_date)
        before = df.index < ex_ts
        if before.any() and ex_ts in df.index and pd.notna(df.at[ex_ts, "open"]):
            factor = float(df.at[ex_ts, "open"]) / float(
                df.loc[before, "close"].iloc[-1]
            )
            if 0 < factor < 1:
                df.loc[before, "adj_factor"] *= factor

    for col in ("open", "high", "low", "close"):
        df[f"{col}_adj"] = (df[col].astype(float) * df["adj_factor"]).round(4)
    df["volume_adj"] = df["volume"]

    rows: list[dict] = []
    for dt, row in df.iterrows():
        rows.append(
            {
                "symbol": sym,
                "trade_date": dt.date(),
                "open_adj": float(row["open_adj"])
                if pd.notna(row["open_adj"])
                else None,
                "high_adj": float(row["high_adj"])
                if pd.notna(row["high_adj"])
                else None,
                "low_adj": float(row["low_adj"]) if pd.notna(row["low_adj"]) else None,
                "close_adj": float(row["close_adj"])
                if pd.notna(row["close_adj"])
                else None,
                "volume_adj": int(row["volume_adj"])
                if pd.notna(row["volume_adj"])
                else None,
                "adj_factor": round(float(row["adj_factor"]), 8),
                "version": 1,
                "computed_at": now,
            }
        )

    with engine.begin() as conn:
        upsert_rows(
            conn,
            adjusted_prices,
            rows,
            conflict_cols=["symbol", "trade_date", "version"],
            update_cols=[
                "open_adj",
                "high_adj",
                "low_adj",
                "close_adj",
                "volume_adj",
                "adj_factor",
                "computed_at",
            ],
        )
    return len(rows)
