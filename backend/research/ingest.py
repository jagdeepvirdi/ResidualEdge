"""
Daily Brief — AI Research Layer Ingestion Engine.

Gathers context for a symbol from:
  - Local adjusted_prices (last 10 days Close and Volume)
  - Local fundamentals table (ROE, D/E, P/E, FCF yield, Promoter %, EPS Growth)
  - yfinance news and calendar (earnings date)
  - Tavily or Brave Search APIs (optional, if keys are set)
"""
from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
import httpx
from sqlalchemy import select, desc
import yfinance as yf

import config
from db.connection import get_engine
from db.models import adjusted_prices, fundamentals
from yf_session import get_session

log = logging.getLogger(__name__)


def _get_price_history(symbol: str) -> dict[str, Any]:
    """Retrieve last 15 days of Close and Volume from local DB."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            stmt = (
                select(
                    adjusted_prices.c.trade_date,
                    adjusted_prices.c.close_adj,
                    adjusted_prices.c.volume_adj,
                )
                .where(adjusted_prices.c.symbol == symbol)
                .order_by(desc(adjusted_prices.c.trade_date))
                .limit(15)
            )
            rows = conn.execute(stmt).fetchall()

        if not rows:
            return {"price_trend_10d_pct": 0.0, "avg_volume_10d": 0, "last_price": 0.0}

        # Chronological order
        df = pd.DataFrame(rows, columns=["trade_date", "close", "volume"])
        df = df.iloc[::-1].reset_index(drop=True)

        last_price = float(df["close"].iloc[-1])
        first_price = float(df["close"].iloc[0])
        trend_pct = ((last_price / first_price) - 1.0) * 100.0 if first_price > 0 else 0.0
        avg_vol = float(df["volume"].tail(10).mean())

        return {
            "last_price": round(last_price, 2),
            "price_history": df.to_dict(orient="records"),
            "price_trend_10d_pct": round(trend_pct, 2),
            "avg_volume_10d": int(avg_vol),
        }
    except Exception as exc:
        log.warning("Ingest: failed to get price history for %s: %s", symbol, exc)
        return {"price_trend_10d_pct": 0.0, "avg_volume_10d": 0, "last_price": 0.0}


def _get_fundamental_metrics(symbol: str) -> dict[str, Any]:
    """Retrieve latest fundamentals from local DB."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            stmt = (
                select(
                    fundamentals.c.roe,
                    fundamentals.c.de_ratio,
                    fundamentals.c.pe_ratio,
                    fundamentals.c.fcf_yield,
                    fundamentals.c.promoter_pct,
                    fundamentals.c.eps_growth_5y,
                )
                .where(fundamentals.c.symbol == symbol)
                .order_by(desc(fundamentals.c.trade_date))
                .limit(1)
            )
            row = conn.execute(stmt).fetchone()

        if row is None:
            return {}

        return {
            "roe": float(row.roe) if row.roe is not None else None,
            "de_ratio": float(row.de_ratio) if row.de_ratio is not None else None,
            "pe_ratio": float(row.pe_ratio) if row.pe_ratio is not None else None,
            "fcf_yield": float(row.fcf_yield) if row.fcf_yield is not None else None,
            "promoter_pct": float(row.promoter_pct) if row.promoter_pct is not None else None,
            "eps_growth_5y": float(row.eps_growth_5y) if row.eps_growth_5y is not None else None,
        }
    except Exception as exc:
        log.warning("Ingest: failed to get fundamentals for %s: %s", symbol, exc)
        return {}


def _search_web_news(symbol: str) -> list[dict[str, str]]:
    """Search for recent news on the web via Tavily or Brave Search if key exists."""
    news = []
    
    # 1. Tavily API Search
    if config.TAVILY_API_KEY:
        try:
            log.info("Ingest: searching Tavily news for %s", symbol)
            url = "https://api.tavily.com/search"
            payload = {
                "api_key": config.TAVILY_API_KEY,
                "query": f"{symbol} stock news India NSE BSE corporate announcements",
                "search_depth": "basic",
                "days": 3,
            }
            res = httpx.post(url, json=payload, timeout=8.0)
            if res.status_code == 200:
                results = res.json().get("results", [])
                for r in results[:4]:
                    news.append({
                        "title": r.get("title", ""),
                        "snippet": r.get("content", ""),
                        "url": r.get("url", ""),
                        "source": "tavily",
                    })
                return news
        except Exception as exc:
            log.warning("Ingest: Tavily news search failed: %s", exc)

    # 2. Brave Search API
    if config.BRAVE_SEARCH_API_KEY:
        try:
            log.info("Ingest: searching Brave Search for %s", symbol)
            url = "https://api.search.brave.com/res/v1/web/search"
            headers = {
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
                "X-Subscription-Token": config.BRAVE_SEARCH_API_KEY,
            }
            params = {
                "q": f"{symbol} stock news India corporate",
                "freshness": "pw",  # past week
                "count": 4,
            }
            res = httpx.get(url, headers=headers, params=params, timeout=8.0)
            if res.status_code == 200:
                results = res.json().get("web", {}).get("results", [])
                for r in results:
                    news.append({
                        "title": r.get("title", ""),
                        "snippet": r.get("description", ""),
                        "url": r.get("url", ""),
                        "source": "brave",
                    })
                return news
        except Exception as exc:
            log.warning("Ingest: Brave news search failed: %s", exc)

    return news


def _fetch_yfinance_news_calendar(symbol: str) -> dict[str, Any]:
    """Fallback: fetch news and calendar from yfinance."""
    out = {"news": [], "earnings_date": None}
    try:
        session = get_session()
        ticker = yf.Ticker(f"{symbol}.NS", session=session)

        # 1. Fetch yfinance news
        yf_news = ticker.news
        if yf_news:
            for item in yf_news[:4]:
                out["news"].append({
                    "title": item.get("title", ""),
                    "snippet": item.get("publisher", ""),
                    "url": item.get("link", ""),
                    "source": "yfinance",
                })

        # 2. Fetch yfinance upcoming earnings calendar
        calendar = ticker.calendar
        if calendar:
            # yfinance returns calendar as dict or df. E.g. {"Earnings Date": [datetime]}
            dates = calendar.get("Earnings Date") or calendar.get("Earnings Dates")
            if dates and isinstance(dates, list) and len(dates) > 0:
                dt = dates[0]
                if isinstance(dt, datetime):
                    out["earnings_date"] = dt.strftime("%Y-%m-%d")
                elif isinstance(dt, date):
                    out["earnings_date"] = dt.strftime("%Y-%m-%d")
                else:
                    out["earnings_date"] = str(dt)
    except Exception as exc:
        log.warning("Ingest: failed to get yfinance news/calendar for %s: %s", symbol, exc)

    return out


def fetch_context_bundle(symbol: str) -> dict[str, Any]:
    """
    Collects a single, rich context dictionary for a symbol to pass to the LLM agent.
    """
    log.info("Ingest: collecting context bundle for %s", symbol)

    # 1. Prices
    price_ctx = _get_price_history(symbol)

    # 2. Fundamentals
    fund_ctx = _get_fundamental_metrics(symbol)

    # 3. Web Search News (Tavily/Brave)
    news_items = _search_web_news(symbol)

    # 4. Fallback yfinance news & calendar
    yf_ctx = _fetch_yfinance_news_calendar(symbol)

    # Combine news feeds
    all_news = news_items if news_items else yf_ctx["news"]

    return {
        "symbol": symbol,
        "last_price": price_ctx["last_price"],
        "price_trend_10d_pct": price_ctx["price_trend_10d_pct"],
        "avg_volume_10d": price_ctx["avg_volume_10d"],
        "price_history": price_ctx.get("price_history", []),
        "fundamentals": fund_ctx,
        "earnings_date": yf_ctx["earnings_date"],
        "news": all_news,
        "as_of_date": str(date.today()),
    }
