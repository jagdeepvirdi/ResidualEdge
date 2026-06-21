"""
Fetches raw (unadjusted) OHLCV + corporate actions from yfinance.

OHLCV goes into ohlcv_raw (immutable layer).
Splits + dividends go into corporate_actions.
Fundamentals (ROE, D/E, P/E, FCF yield, promoter %, EPS growth) go into fundamentals.
All symbols in the equities table with a yf_symbol are fetched, including delisted ones.

Requires a curl_cffi session (from yf_session.get_session()) because yfinance 1.x
mandates curl_cffi for Yahoo Finance API access on Windows; see yf_session.py.

New in Priority 1 (1-A):
  fetch_nse_universe()  — chunked 2Y OHLCV for all symbols in equities table; retry/backoff
  fetch_fundamentals()  — per-symbol key ratios from yfinance ticker.info
"""

import logging
import time
from collections.abc import Callable
from datetime import date, datetime, timezone

import pandas as pd
import yfinance as yf
from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import corporate_actions, equities, fundamentals, ohlcv_raw
from db.upsert import upsert_rows
from yf_session import get_session

log = logging.getLogger(__name__)


def _symbols_with_yf() -> list[tuple[str, str]]:
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(equities.c.symbol, equities.c.yf_symbol).where(
                equities.c.yf_symbol.isnot(None)
            )
        ).fetchall()
    return [(r.symbol, r.yf_symbol) for r in rows]


def _end_date() -> str:
    return config.DATA_END_DATE or datetime.now().strftime("%Y-%m-%d")


def _extract_ohlcv(df: pd.DataFrame, yf_syms: list[str]) -> dict[str, pd.DataFrame]:
    """
    Normalise yfinance 1.x download (Price, Ticker) MultiIndex to {yf_sym: ohlcv_df}.
    Also handles single-ticker flat columns as a fallback.
    """
    if not isinstance(df.columns, pd.MultiIndex):
        return {yf_syms[0]: df} if yf_syms else {}

    level0 = set(df.columns.get_level_values(0).unique())
    price_fields = {"Open", "High", "Low", "Close", "Volume", "Adj Close"}

    if level0 & price_fields:
        # yfinance 1.x: (Price, Ticker) — cross-section at level 1
        out: dict[str, pd.DataFrame] = {}
        for t in df.columns.get_level_values(1).unique():
            if t in set(yf_syms):
                out[t] = df.xs(t, level=1, axis=1)
        return out
    else:
        # yfinance 0.2.x: (Ticker, Price) — cross-section at level 0
        return {
            t: df[t]
            for t in df.columns.get_level_values(0).unique()
            if t in set(yf_syms)
        }


def fetch_ohlcv(
    progress_cb: Callable[[int, int], None] | None = None,
) -> int:
    sym_map = _symbols_with_yf()
    if not sym_map:
        log.warning("No symbols found — run load_universe() first")
        return 0

    session = get_session()
    batch_size = config.YFINANCE_BATCH_SIZE
    start, end = config.DATA_START_DATE, _end_date()
    total = 0
    n_batches = (len(sym_map) + batch_size - 1) // batch_size

    for batch_idx in range(n_batches):
        batch = sym_map[batch_idx * batch_size : (batch_idx + 1) * batch_size]
        yf_syms = [yf_sym for _, yf_sym in batch]
        sym_of = {yf_sym: nse for nse, yf_sym in batch}

        log.info("OHLCV batch %d/%d: %s", batch_idx + 1, n_batches, yf_syms)

        try:
            df = yf.download(
                yf_syms,
                start=start,
                end=end,
                auto_adjust=False,
                progress=False,
                session=session,
            )
        except Exception as exc:
            log.error("yfinance download failed for batch %s: %s", yf_syms, exc)
            continue

        if df.empty:
            log.warning("Empty response for batch %s — skipping", yf_syms)
            continue

        ticker_data = _extract_ohlcv(df, yf_syms)
        now = datetime.now(tz=timezone.utc)
        rows: list[dict] = []

        for yf_sym, sub in ticker_data.items():
            nse_sym = sym_of.get(yf_sym)
            if not nse_sym:
                continue
            sub = sub.dropna(subset=["Close"])
            for dt, row in sub.iterrows():
                rows.append(
                    {
                        "symbol": nse_sym,
                        "trade_date": dt.date(),
                        "open": float(row["Open"])
                        if pd.notna(row.get("Open"))
                        else None,
                        "high": float(row["High"])
                        if pd.notna(row.get("High"))
                        else None,
                        "low": float(row["Low"]) if pd.notna(row.get("Low")) else None,
                        "close": float(row["Close"])
                        if pd.notna(row.get("Close"))
                        else None,
                        "volume": int(row["Volume"])
                        if pd.notna(row.get("Volume"))
                        else None,
                        "source": "yfinance",
                        "ingested_at": now,
                    }
                )

        if rows:
            with get_engine().begin() as conn:
                n = upsert_rows(
                    conn,
                    ohlcv_raw,
                    rows,
                    conflict_cols=["symbol", "trade_date"],
                    update_cols=[
                        "open",
                        "high",
                        "low",
                        "close",
                        "volume",
                        "ingested_at",
                    ],
                )
            total += n
            log.info("  → upserted %d OHLCV rows", n)

        if progress_cb:
            progress_cb(min((batch_idx + 1) * batch_size, len(sym_map)), len(sym_map))

    return total


def fetch_corporate_actions() -> int:
    """
    Fetches splits and dividends for every symbol via ticker.dividends / ticker.splits.
    Uses .dividends and .splits directly (ticker.actions has a bug in yfinance 1.3.x).
    """
    sym_map = _symbols_with_yf()
    session = get_session()
    total = 0
    now = datetime.now(tz=timezone.utc)

    for nse_sym, yf_sym in sym_map:
        if nse_sym in _YF_SYMBOL_OVERRIDES:
            alt = _YF_SYMBOL_OVERRIDES[nse_sym]
            if alt is None:
                continue
            yf_sym = alt

        rows: list[dict] = []

        try:
            t = yf.Ticker(yf_sym, session=session)

            # Dividends
            try:
                divs = t.dividends
                for ex_dt, amount in divs.items():
                    if pd.notna(amount) and amount > 0:
                        rows.append(
                            {
                                "symbol": nse_sym,
                                "action_type": "dividend",
                                "ex_date": ex_dt.date(),
                                "ratio": None,
                                "amount": float(amount),
                                "record_date": None,
                                "source": "yfinance",
                                "created_at": now,
                            }
                        )
            except Exception as exc:
                log.warning("Dividends fetch failed for %s: %s", yf_sym, exc)

            # Splits
            try:
                splits = t.splits
                for ex_dt, ratio in splits.items():
                    if pd.notna(ratio) and ratio > 0 and ratio != 1.0:
                        rows.append(
                            {
                                "symbol": nse_sym,
                                "action_type": "split",
                                "ex_date": ex_dt.date(),
                                "ratio": float(ratio),
                                "amount": None,
                                "record_date": None,
                                "source": "yfinance",
                                "created_at": now,
                            }
                        )
            except Exception as exc:
                log.warning("Splits fetch failed for %s: %s", yf_sym, exc)

        except Exception as exc:
            msg = str(exc)
            if any(k in msg for k in _404_SIGNALS):
                log.info(
                    "Symbol not found in Yahoo Finance (renamed/delisted?): %s", yf_sym
                )
            else:
                log.warning("Ticker init failed for %s: %s", yf_sym, exc)
            continue

        if rows:
            with get_engine().begin() as conn:
                upsert_rows(
                    conn,
                    corporate_actions,
                    rows,
                    conflict_cols=["symbol", "action_type", "ex_date"],
                    update_cols=["ratio", "amount", "created_at"],
                )
            total += len(rows)

    log.info("fetch_corporate_actions: %d rows", total)
    return total


# ---------------------------------------------------------------------------
# 1-A: NSE bulk OHLCV downloader (DATA_START_DATE → today, retry/backoff)
# ---------------------------------------------------------------------------

_UNIVERSE_RETRY_MAX = 3
_UNIVERSE_RETRY_BASE_DELAY = 2.0  # seconds for generic errors; doubles each retry
_RATE_LIMIT_BASE_DELAY = 30.0  # seconds for 429 / rate-limit errors; doubles each retry
_RATE_LIMIT_SIGNALS = ("RateLimit", "429", "Too Many", "rate limit", "rate_limit")
_404_SIGNALS = ("404", "Not Found", "Quote not found")

# NSE symbols that yfinance cannot resolve — map to None to skip entirely,
# or to a replacement ticker string to use instead of "<NSE>.NS".
# Add entries here whenever a stock is renamed, delisted, or uses a different
# Yahoo Finance identifier than the standard "<NSE_SYMBOL>.NS" form.
_YF_SYMBOL_OVERRIDES: dict[str, str | None] = {
    # Corporate restructuring / demergers
    "TATAMOTORS": "TMCV.NS",  # Demerged; Yahoo Finance tracks CV division as TMCV.NS
    # No Yahoo Finance coverage
    "LTIM": None,  # LTIMindtree (LTI+Mindtree merger Jan 2023) — not indexed by YF
    "ZOMATO": None,  # Yahoo Finance API returns no data for ZOMATO.NS
    # Delisted / suspended
    "VIDEOCONIND": None,  # Videocon Industries — under IBC, suspended/delisted
    "RPOWER": None,  # Reliance Power — long-term trading suspension periods
}


def _download_with_retry(
    yf_syms: list[str],
    start: str,
    end: str,
    session,
    max_retries: int = _UNIVERSE_RETRY_MAX,
) -> pd.DataFrame:
    """
    Download OHLCV with exponential backoff.
    Detects 429 / rate-limit responses and applies a longer base delay (30s).
    Raises on all retries exhausted.
    """
    for attempt in range(max_retries):
        try:
            return yf.download(
                yf_syms,
                start=start,
                end=end,
                auto_adjust=False,
                progress=False,
                session=session,
            )
        except Exception as exc:
            if attempt < max_retries - 1:
                msg = str(exc)
                is_rate_limit = any(k in msg for k in _RATE_LIMIT_SIGNALS)
                base = (
                    _RATE_LIMIT_BASE_DELAY
                    if is_rate_limit
                    else _UNIVERSE_RETRY_BASE_DELAY
                )
                delay = base * (2**attempt)
                label = "rate-limit" if is_rate_limit else "error"
                log.warning(
                    "OHLCV download attempt %d/%d [%s]: %s — retrying in %.0fs",
                    attempt + 1,
                    max_retries,
                    label,
                    exc,
                    delay,
                )
                time.sleep(delay)
            else:
                raise


def _ensure_universe_in_equities() -> None:
    """Upsert every NIFTY_500_UNIVERSE symbol into the equities table if absent."""
    now = datetime.now(tz=timezone.utc)
    rows = [
        {
            "symbol": sym,
            "name": sym,  # placeholder — overwritten if CSV has details
            "yf_symbol": sym + ".NS",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        for sym in config.NIFTY_500_UNIVERSE
    ]
    with get_engine().begin() as conn:
        # Only insert; don't overwrite richer records already in the table
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        dialect = conn.dialect.name
        insert_fn = pg_insert if dialect == "postgresql" else sqlite_insert
        stmt = insert_fn(equities).values(rows)
        stmt = stmt.on_conflict_do_nothing(index_elements=["symbol"])
        conn.execute(stmt)
    log.info("_ensure_universe_in_equities: %d symbols checked", len(rows))


def fetch_nse_universe(
    progress_cb: Callable[[int, int], None] | None = None,
) -> int:
    """
    Download daily OHLCV from DATA_START_DATE (default 2015-01-01) for every symbol in the equities table.

    Steps:
    1. Ensure all universe symbols are present in the equities table.
    2. Read all symbols from the equities table (includes manually seeded extras).
    3. Fetch OHLCV in batches with exponential-backoff retry.
    4. Upsert into ohlcv_raw.

    Emits pipeline status events at start, per-batch progress, and completion.
    """
    from publisher import publish_event

    publish_event("NSE Universe Fetch", "running", message="seeding equities table")
    _ensure_universe_in_equities()

    sym_map = _symbols_with_yf()
    if not sym_map:
        log.warning("fetch_nse_universe: no symbols in equities table")
        publish_event("NSE Universe Fetch", "error", message="no symbols found")
        return 0

    start = config.DATA_START_DATE  # 2015-01-01 by default — covers COVID drawdown
    end = _end_date()

    session = get_session()
    batch_size = config.YFINANCE_BATCH_SIZE
    n_batches = (len(sym_map) + batch_size - 1) // batch_size
    total = 0

    log.info(
        "fetch_nse_universe: %d symbols in %d batches (%s → %s)",
        len(sym_map),
        n_batches,
        start,
        end,
    )

    for batch_idx in range(n_batches):
        batch = sym_map[batch_idx * batch_size : (batch_idx + 1) * batch_size]
        yf_syms = [yf_sym for _, yf_sym in batch]
        sym_of = {yf_sym: nse for nse, yf_sym in batch}

        log.info("Universe batch %d/%d: %s", batch_idx + 1, n_batches, yf_syms)

        try:
            df = _download_with_retry(yf_syms, start, end, session)
        except Exception as exc:
            log.error("Universe batch %d failed after retries: %s", batch_idx + 1, exc)
            continue

        if df.empty:
            log.warning(
                "Empty response for universe batch %d — skipping", batch_idx + 1
            )
            continue

        ticker_data = _extract_ohlcv(df, yf_syms)
        now = datetime.now(tz=timezone.utc)
        rows: list[dict] = []

        for yf_sym, sub in ticker_data.items():
            nse_sym = sym_of.get(yf_sym)
            if not nse_sym:
                continue
            sub = sub.dropna(subset=["Close"])
            for dt, row in sub.iterrows():
                rows.append(
                    {
                        "symbol": nse_sym,
                        "trade_date": dt.date(),
                        "open": float(row["Open"])
                        if pd.notna(row.get("Open"))
                        else None,
                        "high": float(row["High"])
                        if pd.notna(row.get("High"))
                        else None,
                        "low": float(row["Low"]) if pd.notna(row.get("Low")) else None,
                        "close": float(row["Close"])
                        if pd.notna(row.get("Close"))
                        else None,
                        "volume": int(row["Volume"])
                        if pd.notna(row.get("Volume"))
                        else None,
                        "source": "yfinance",
                        "ingested_at": now,
                    }
                )

        if rows:
            with get_engine().begin() as conn:
                n = upsert_rows(
                    conn,
                    ohlcv_raw,
                    rows,
                    conflict_cols=["symbol", "trade_date"],
                    update_cols=[
                        "open",
                        "high",
                        "low",
                        "close",
                        "volume",
                        "ingested_at",
                    ],
                )
            total += n
            log.info("  → upserted %d rows", n)

        done = min((batch_idx + 1) * batch_size, len(sym_map))
        if progress_cb:
            progress_cb(done, len(sym_map))
        publish_event(
            "NSE Universe Fetch",
            "running",
            rows_processed=done,
            message=f"batch {batch_idx + 1}/{n_batches}",
        )

    publish_event(
        "NSE Universe Fetch",
        "done",
        rows_processed=total,
        message=f"{total} OHLCV rows for {len(sym_map)} symbols",
    )
    log.info("fetch_nse_universe: complete — %d rows", total)
    return total


# ---------------------------------------------------------------------------
# 1-A: Fundamentals fetcher
# ---------------------------------------------------------------------------


def fetch_fundamentals(
    progress_cb: Callable[[int, int], None] | None = None,
) -> int:
    """
    Fetch key fundamental metrics for every symbol in the equities table.

    Metrics via yfinance ticker.info:
      ROE            — returnOnEquity (fraction)
      D/E ratio      — debtToEquity
      P/E ratio      — trailingPE
      FCF yield      — freeCashflow / marketCap
      Promoter %     — heldPercentInsiders (best proxy for NSE)
      EPS growth     — earningsGrowth (YoY proxy)
      Market cap     — marketCap (INR absolute; ÷1e7 = ₹Cr)
      Price/Book     — priceToBook
      Dividend yield — dividendYield (fraction)
      Revenue growth — revenueGrowth (YoY fraction)
      Net margin     — profitMargins (fraction)
      EBITDA margin  — ebitdaMargins (fraction)
      52W high/low   — fiftyTwoWeekHigh / fiftyTwoWeekLow (INR)
      Beta 1Y        — beta

    Upserts one row per (symbol, today) into the fundamentals table.
    """
    from publisher import publish_event

    publish_event("Fundamentals Fetch", "running")

    sym_map = _symbols_with_yf()
    if not sym_map:
        publish_event("Fundamentals Fetch", "error", message="no symbols found")
        return 0

    session = get_session()
    today = date.today()
    now = datetime.now(tz=timezone.utc)
    total = 0
    n = len(sym_map)

    for i, (nse_sym, yf_sym) in enumerate(sym_map):
        # Apply symbol overrides: None = skip; str = use alternative ticker
        if nse_sym in _YF_SYMBOL_OVERRIDES:
            alt = _YF_SYMBOL_OVERRIDES[nse_sym]
            if alt is None:
                log.debug(
                    "Skipping %s — known yfinance skip (delisted/suspended)", nse_sym
                )
                if progress_cb:
                    progress_cb(i + 1, n)
                continue
            yf_sym = alt

        try:
            t = yf.Ticker(yf_sym, session=session)
            info = t.info or {}

            mktcap = info.get("marketCap") or 0
            fcf = info.get("freeCashflow") or 0
            fcf_yield_val = float(fcf) / float(mktcap) if mktcap else None

            row: dict = {
                "symbol": nse_sym,
                "trade_date": today,
                "roe": info.get("returnOnEquity"),
                "de_ratio": info.get("debtToEquity"),
                "pe_ratio": info.get("trailingPE"),
                "fcf_yield": fcf_yield_val,
                "promoter_pct": info.get("heldPercentInsiders"),
                "eps_growth_5y": info.get("earningsGrowth"),
                "market_cap": int(mktcap) if mktcap else None,
                "price_to_book": info.get("priceToBook"),
                "dividend_yield": info.get("dividendYield"),
                "revenue_growth": info.get("revenueGrowth"),
                "net_margin": info.get("profitMargins"),
                "ebitda_margin": info.get("ebitdaMargins"),
                "week52_high": info.get("fiftyTwoWeekHigh"),
                "week52_low": info.get("fiftyTwoWeekLow"),
                "beta_1y": info.get("beta"),
                "fetched_at": now,
            }

            with get_engine().begin() as conn:
                upsert_rows(
                    conn,
                    fundamentals,
                    [row],
                    conflict_cols=["symbol", "trade_date"],
                    update_cols=[
                        "roe",
                        "de_ratio",
                        "pe_ratio",
                        "fcf_yield",
                        "promoter_pct",
                        "eps_growth_5y",
                        "market_cap",
                        "price_to_book",
                        "dividend_yield",
                        "revenue_growth",
                        "net_margin",
                        "ebitda_margin",
                        "week52_high",
                        "week52_low",
                        "beta_1y",
                        "fetched_at",
                    ],
                )
            total += 1

        except Exception as exc:
            msg = str(exc)
            if any(k in msg for k in _404_SIGNALS):
                log.info(
                    "Symbol not found in Yahoo Finance (renamed/delisted?): %s — %s",
                    yf_sym,
                    msg[:120],
                )
            elif any(k in msg for k in _RATE_LIMIT_SIGNALS):
                log.warning(
                    "Rate-limited fetching fundamentals for %s — skipping", yf_sym
                )
            else:
                log.warning("Fundamentals fetch failed for %s: %s", yf_sym, exc)

        if progress_cb:
            progress_cb(i + 1, n)
        if (i + 1) % 20 == 0:
            publish_event(
                "Fundamentals Fetch",
                "running",
                rows_processed=i + 1,
                message=f"{i + 1}/{n} symbols processed",
            )

    publish_event(
        "Fundamentals Fetch",
        "done",
        rows_processed=total,
        message=f"fundamentals for {total}/{n} symbols",
    )
    log.info("fetch_fundamentals: %d/%d symbols", total, n)
    return total
