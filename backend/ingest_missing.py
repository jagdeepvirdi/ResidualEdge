"""
One-shot script: fetch OHLCV + corporate actions for active equities that
have no data in ohlcv_raw.

Usage (from the backend/ directory):
    python ingest_missing.py

Respects the same _YF_SYMBOL_OVERRIDES and retry logic as fetch_nse_universe.
Safe to re-run: upserts are idempotent.
"""

import logging
import sys
import time
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf
from sqlalchemy import text

import config
from db.connection import get_engine, init_db
from db.models import corporate_actions, ohlcv_raw
from db.upsert import upsert_rows
from ingestion.ohlcv_fetcher import (
    _YF_SYMBOL_OVERRIDES,
    _404_SIGNALS,
    _RATE_LIMIT_SIGNALS,
    _download_with_retry,
    _extract_ohlcv,
)
from yf_session import get_session

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
log = logging.getLogger("ingest_missing")


def _missing_symbols() -> list[tuple[str, str]]:
    """Return (nse_symbol, yf_symbol) for active equities with no ohlcv_raw rows."""
    with get_engine().connect() as conn:
        rows = conn.execute(
            text("""
            SELECT e.symbol, e.yf_symbol
            FROM equities e
            WHERE e.is_active = 1
              AND e.yf_symbol IS NOT NULL
              AND e.symbol NOT IN (SELECT DISTINCT symbol FROM ohlcv_raw)
            ORDER BY e.symbol
        """)
        ).fetchall()
    return [(r[0], r[1]) for r in rows]


def ingest_ohlcv(sym_map: list[tuple[str, str]]) -> int:
    """Download OHLCV from DATA_START_DATE for all symbols in sym_map."""
    if not sym_map:
        log.info("No symbols to ingest — all up to date.")
        return 0

    # Apply symbol overrides
    effective: list[tuple[str, str]] = []
    for nse, yf_sym in sym_map:
        if nse in _YF_SYMBOL_OVERRIDES:
            alt = _YF_SYMBOL_OVERRIDES[nse]
            if alt is None:
                log.info("Skipping %s (override: skip)", nse)
                continue
            log.info("Override %s → %s", nse, alt)
            effective.append((nse, alt))
        else:
            effective.append((nse, yf_sym))

    session = get_session()
    start = config.DATA_START_DATE
    end = datetime.now().strftime("%Y-%m-%d")
    batch_size = config.YFINANCE_BATCH_SIZE
    n_batches = (len(effective) + batch_size - 1) // batch_size
    total = 0

    log.info(
        "Fetching OHLCV for %d symbols in %d batches (%s → %s)",
        len(effective),
        n_batches,
        start,
        end,
    )

    for batch_idx in range(n_batches):
        batch = effective[batch_idx * batch_size : (batch_idx + 1) * batch_size]
        yf_syms = [yf_sym for _, yf_sym in batch]
        sym_of = {yf_sym: nse for nse, yf_sym in batch}

        log.info("Batch %d/%d: %s", batch_idx + 1, n_batches, yf_syms)

        try:
            df = _download_with_retry(yf_syms, start, end, session)
        except Exception as exc:
            log.error("Batch %d failed after retries: %s", batch_idx + 1, exc)
            continue

        if df.empty:
            log.warning("Empty response for batch %d — skipping", batch_idx + 1)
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
        else:
            log.warning("  → no data returned for batch %d", batch_idx + 1)

    return total


def ingest_corporate_actions(sym_map: list[tuple[str, str]]) -> int:
    """Fetch dividends and splits for the given symbols."""
    session = get_session()
    now = datetime.now(tz=timezone.utc)
    total = 0

    for nse_sym, yf_sym in sym_map:
        if nse_sym in _YF_SYMBOL_OVERRIDES:
            alt = _YF_SYMBOL_OVERRIDES[nse_sym]
            if alt is None:
                continue
            yf_sym = alt

        rows: list[dict] = []
        try:
            t = yf.Ticker(yf_sym, session=session)

            try:
                for ex_dt, amount in t.dividends.items():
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
                log.warning("Dividends failed for %s: %s", yf_sym, exc)

            try:
                for ex_dt, ratio in t.splits.items():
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
                log.warning("Splits failed for %s: %s", yf_sym, exc)

        except Exception as exc:
            msg = str(exc)
            if any(k in msg for k in _404_SIGNALS):
                log.info("Not found on Yahoo Finance (renamed?): %s", yf_sym)
            elif any(k in msg for k in _RATE_LIMIT_SIGNALS):
                log.warning("Rate-limited for %s — skipping", yf_sym)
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
            log.info("  %s: %d corporate action rows", nse_sym, len(rows))

    return total


def main() -> None:
    init_db()

    sym_map = _missing_symbols()
    if not sym_map:
        log.info("Nothing to do — all active symbols already have OHLCV data.")
        sys.exit(0)

    log.info("Found %d active symbols with no OHLCV data:", len(sym_map))
    for nse, yf_sym in sym_map:
        log.info("  %-20s  %s", nse, yf_sym)

    t0 = time.perf_counter()

    log.info("─── Stage 1: OHLCV ───")
    ohlcv_rows = ingest_ohlcv(sym_map)
    log.info("OHLCV complete: %d rows in %.1fs", ohlcv_rows, time.perf_counter() - t0)

    log.info("─── Stage 2: Corporate actions ───")
    ca_rows = ingest_corporate_actions(sym_map)
    log.info("Corporate actions complete: %d rows", ca_rows)

    log.info("─── Summary ───")
    # Report what we actually got
    sym_list = [s for s, _ in sym_map]
    placeholders = ",".join(f"'{s}'" for s in sym_list)
    with get_engine().connect() as conn:
        result = conn.execute(
            text(f"""
            SELECT symbol, COUNT(*) as rows,
                   MIN(trade_date) as from_date, MAX(trade_date) as to_date
            FROM ohlcv_raw
            WHERE symbol IN ({placeholders})
            GROUP BY symbol
            ORDER BY symbol
        """)
        ).fetchall()

    fetched = {r[0] for r in result}
    got_nothing = [s for s, _ in sym_map if s not in fetched]

    log.info("Got data for %d/%d symbols:", len(result), len(sym_map))
    for r in result:
        log.info("  %-20s  %5d rows  %s → %s", r[0], r[1], r[2], r[3])

    if got_nothing:
        log.warning("No data returned for %d symbols:", len(got_nothing))
        for s in got_nothing:
            log.warning("  %s  (check yf_symbol or consider marking inactive)", s)

    log.info("Done in %.1fs", time.perf_counter() - t0)


if __name__ == "__main__":
    main()
