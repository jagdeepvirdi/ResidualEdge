"""
Fetches macro / benchmark indices from yfinance.
Used by the OVB scanner as control variables in the long-form regression.
"""

import logging
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

import config
from db.connection import get_engine
from db.models import macro_data
from db.upsert import upsert_rows
from ingestion.dates import yf_end_date
from yf_session import get_session

log = logging.getLogger(__name__)

MACRO_TICKERS: list[str] = [
    "^NSEI",  # Nifty 50 — primary market factor
    "^NSEBANK",  # Nifty Bank — Financials sector proxy
    "^CNXIT",  # Nifty IT
    "^CNXAUTO",  # Nifty Auto
    "^CNXPHARMA",  # Nifty Pharma
    "^CNXFMCG",  # Nifty FMCG
    "^CNXMETAL",  # Nifty Metal
    "^INDIAVIX",  # India VIX — volatility control
    "USDINR=X",  # USD/INR — currency control
    "CL=F",  # Crude Oil WTI — commodity / macro control
]

SECTOR_TO_MACRO: dict[str, str] = {
    "IT": "^CNXIT",
    "Financials": "^NSEBANK",
    "Auto": "^CNXAUTO",
    "Healthcare": "^CNXPHARMA",
    "FMCG": "^CNXFMCG",
    "Materials": "^CNXMETAL",
    "Energy": "^NSEI",
    "Utilities": "^NSEI",
    "Telecom": "^NSEI",
    "Consumer": "^CNXFMCG",
    "Industrials": "^NSEI",
    "Real Estate": "^NSEI",
}


def _extract_closes(df: pd.DataFrame, tickers: list[str]) -> dict[str, pd.Series]:
    """Return {ticker: close_series} from yfinance 1.x (Price, Ticker) MultiIndex."""
    if not isinstance(df.columns, pd.MultiIndex):
        return (
            {tickers[0]: df["Close"].dropna()}
            if tickers and "Close" in df.columns
            else {}
        )

    level0 = set(df.columns.get_level_values(0).unique())
    price_fields = {"Open", "High", "Low", "Close", "Volume", "Adj Close"}

    result: dict[str, pd.Series] = {}
    if level0 & price_fields:
        # yfinance 1.x: (Price, Ticker)
        for t in df.columns.get_level_values(1).unique():
            if t in set(tickers) and ("Close", t) in df.columns:
                result[t] = df[("Close", t)].dropna()
    else:
        # yfinance 0.2.x: (Ticker, Price)
        for t in df.columns.get_level_values(0).unique():
            if t in set(tickers):
                try:
                    result[t] = df[(t, "Close")].dropna()
                except KeyError:
                    pass
    return result


def fetch_macro_data() -> int:
    start = config.DATA_START_DATE
    end = yf_end_date()
    now = datetime.now(tz=timezone.utc)
    session = get_session()

    log.info("Fetching %d macro tickers %s → %s", len(MACRO_TICKERS), start, end)

    try:
        df = yf.download(
            MACRO_TICKERS,
            start=start,
            end=end,
            auto_adjust=True,
            progress=False,
            session=session,
        )
    except Exception as exc:
        log.error("yfinance macro download failed: %s", exc)
        return 0

    if df.empty:
        log.warning("Empty macro response")
        return 0

    ticker_closes = _extract_closes(df, MACRO_TICKERS)
    total = 0

    for ticker, series in ticker_closes.items():
        if series.empty:
            continue
        ret = series.pct_change()
        rows: list[dict] = []
        for dt, close_val in series.items():
            r = ret.loc[dt]
            rows.append(
                {
                    "ticker": ticker,
                    "trade_date": dt.date(),
                    "close": float(close_val),
                    "daily_return": float(r) if pd.notna(r) else None,
                    "source": "yfinance",
                    "ingested_at": now,
                }
            )
        if rows:
            with get_engine().begin() as conn:
                upsert_rows(
                    conn,
                    macro_data,
                    rows,
                    conflict_cols=["ticker", "trade_date"],
                    update_cols=["close", "daily_return", "ingested_at"],
                )
            total += len(rows)
            log.info("  %s: %d rows", ticker, len(rows))

    missing = [t for t in MACRO_TICKERS if t not in ticker_closes]
    if missing:
        log.warning("No data returned for macro tickers: %s", missing)

    return total
