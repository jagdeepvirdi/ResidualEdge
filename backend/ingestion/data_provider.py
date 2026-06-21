"""
DataProvider protocol — abstract interface over market data sources.

yfinance is a screen-scraper that has broken in the past. By coding ingestion
logic against this protocol, any provider (Upstox, paid data vendors, a test
stub) can be swapped in without rewriting the ingestion layer.

Implementations
---------------
YFinanceProvider — backed by yfinance + curl_cffi browser session (default)
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable

import pandas as pd


@runtime_checkable
class DataProvider(Protocol):
    """Abstract interface for fetching market data."""

    def get_ohlcv(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        """
        Return OHLCV for *symbol* over [start, end] (ISO date strings).
        Columns: Open, High, Low, Close, Volume.  Index: DatetimeIndex (UTC).
        Returns an empty DataFrame if no data is available.
        """
        ...

    def get_dividends(self, symbol: str) -> pd.Series:
        """
        Return dividend amounts indexed by ex-date (DatetimeIndex).
        Returns an empty Series if no data is available.
        """
        ...

    def get_splits(self, symbol: str) -> pd.Series:
        """
        Return split ratios indexed by ex-date (DatetimeIndex).
        Returns an empty Series if no data is available.
        """
        ...

    def get_info(self, symbol: str) -> dict:
        """
        Return a dict of fundamental/meta information.
        Keys of interest: returnOnEquity, debtToEquity, trailingPE,
        freeCashflow, marketCap, heldPercentInsiders, earningsGrowth.
        Returns {} if not available.
        """
        ...


class YFinanceProvider:
    """DataProvider backed by yfinance + curl_cffi session."""

    def __init__(self) -> None:
        from yf_session import get_session
        self._session = get_session()

    def get_ohlcv(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        import yfinance as yf
        df = yf.download(
            symbol, start=start, end=end,
            auto_adjust=False, progress=False,
            session=self._session,
        )
        if df.empty:
            return pd.DataFrame()
        # Flatten multi-index returned by yfinance 1.x single-ticker downloads
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        return df

    def get_dividends(self, symbol: str) -> pd.Series:
        import yfinance as yf
        try:
            return yf.Ticker(symbol, session=self._session).dividends
        except Exception:
            return pd.Series(dtype=float)

    def get_splits(self, symbol: str) -> pd.Series:
        import yfinance as yf
        try:
            return yf.Ticker(symbol, session=self._session).splits
        except Exception:
            return pd.Series(dtype=float)

    def get_info(self, symbol: str) -> dict:
        import yfinance as yf
        try:
            return yf.Ticker(symbol, session=self._session).info or {}
        except Exception:
            return {}
