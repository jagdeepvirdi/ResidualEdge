"""
Log-Normal Scale Transformation Layer.

Right-tailed variables are log-transformed before feeding into regression layers
(OVB scanner, Elastic-Net) to reduce skewness and satisfy OLS assumptions.

Computed features per symbol × date:
  log_volume     = log(volume + 1)
  log_adtv       = log(rolling-30d mean(close × volume) + 1)   [Avg Daily Traded Value]
  log_market_cap = log(close_adj + 1)   [price-level proxy; replace with true MCap when available]
"""
import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sqlalchemy import select

from db.connection import get_engine
from db.models import adjusted_prices, equities, log_features
from db.upsert import upsert_rows

log = logging.getLogger(__name__)

ADTV_WINDOW = 30


def compute_log_features(symbols: list[str] | None = None) -> int:
    engine = get_engine()
    if symbols is None:
        with engine.connect() as conn:
            symbols = [r.symbol for r in conn.execute(select(equities.c.symbol)).fetchall()]

    total = 0
    for sym in symbols:
        total += _transform_symbol(sym)
    log.info("compute_log_features: %d rows across %d symbols", total, len(symbols))
    return total


def _transform_symbol(sym: str) -> int:
    engine = get_engine()
    now = datetime.now(tz=timezone.utc)

    with engine.connect() as conn:
        rows = conn.execute(
            select(adjusted_prices).where(adjusted_prices.c.symbol == sym)
            .order_by(adjusted_prices.c.trade_date)
        ).fetchall()

    if not rows:
        return 0

    df = pd.DataFrame([r._asdict() for r in rows])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df = df.set_index("trade_date").sort_index()

    volume = df["volume_adj"].astype(float).clip(lower=0)
    close  = df["close_adj"].astype(float).clip(lower=0)

    adtv = (close * volume).rolling(window=ADTV_WINDOW, min_periods=5).mean()

    df["log_volume"]     = np.log1p(volume)
    df["log_adtv"]       = np.log1p(adtv)
    df["log_market_cap"] = np.log1p(close)

    out: list[dict] = []
    for dt, row in df.iterrows():
        out.append({
            "symbol":        sym,
            "trade_date":    dt.date(),
            "log_market_cap": round(float(row["log_market_cap"]), 8) if pd.notna(row["log_market_cap"]) else None,
            "log_adtv":      round(float(row["log_adtv"]),       8) if pd.notna(row["log_adtv"])       else None,
            "log_volume":    round(float(row["log_volume"]),      8) if pd.notna(row["log_volume"])      else None,
            "version":       1,
            "computed_at":   now,
        })

    with engine.begin() as conn:
        upsert_rows(
            conn, log_features, out,
            conflict_cols=["symbol", "trade_date", "version"],
            update_cols=["log_market_cap", "log_adtv", "log_volume", "computed_at"],
        )
    return len(out)
