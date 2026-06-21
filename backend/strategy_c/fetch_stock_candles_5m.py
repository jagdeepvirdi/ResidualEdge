"""
fetch_stock_candles_5m.py

Downloads 5-minute historical candles from the Upstox API for symbols in the watchlist.
Saves per-symbol CSVs and merges them into a combined all_candles.csv.
Falls back to generating realistic mock candles if UPSTOX_ACCESS_TOKEN is not configured.
"""
from __future__ import annotations

import os
import sys
import time
import json
import logging
from datetime import datetime, date, timedelta
from pathlib import Path
import httpx
import pandas as pd
import numpy as np

import config
from publisher import publish_event
from strategy_c.watchlist.build_watchlist import build_watchlist

log = logging.getLogger(__name__)
STAGE = "Stock Fetch"

def mask_token(token: str) -> str:
    if not token:
        return ""
    if len(token) <= 8:
        return "..."
    return f"{token[:4]}...{token[-4:]}"

def generate_mock_candles(symbol: str, token: str, start_date: date, end_date: date) -> pd.DataFrame:
    """Generate realistic 5-minute mock candles during market hours (09:15 - 15:30 IST) on weekdays."""
    log.info("Generating mock candles for %s (%s to %s)", symbol, start_date, end_date)
    candles = []
    
    # Random walk seed based on symbol name
    np.random.seed(abs(hash(symbol)) % 2**32)
    base_price = 100.0 + np.random.uniform(50.0, 1500.0)
    daily_vol = np.random.uniform(0.01, 0.03)
    five_min_vol = daily_vol / np.sqrt(75) # 75 candles per day
    
    current_date = start_date
    while current_date <= end_date:
        # Skip weekends
        if current_date.weekday() >= 5:
            current_date += timedelta(days=1)
            continue
            
        price = base_price
        # 09:15 to 15:30 (inclusive of start, 5m steps)
        # 75 intervals: 9:15, 9:20, ..., 15:25, 15:30
        current_time = datetime.combine(current_date, datetime.min.time()).replace(hour=9, minute=15)
        end_time = datetime.combine(current_date, datetime.min.time()).replace(hour=15, minute=30)
        
        while current_time <= end_time:
            # Timestamp format matching Upstox response: "2026-06-19T09:15:00+05:30"
            ts_str = current_time.strftime("%Y-%m-%dT%H:%M:%S+05:30")
            
            # Random walk step
            ret = np.random.normal(0, five_min_vol)
            open_p = price
            close_p = price * (1.0 + ret)
            high_p = max(open_p, close_p) * (1.0 + abs(np.random.normal(0, five_min_vol * 0.5)))
            low_p = min(open_p, close_p) * (1.0 - abs(np.random.normal(0, five_min_vol * 0.5)))
            volume = int(np.random.exponential(10000) + 1000)
            
            candles.append({
                "timestamp": ts_str,
                "open": round(open_p, 2),
                "high": round(high_p, 2),
                "low": round(low_p, 2),
                "close": round(close_p, 2),
                "volume": volume,
                "oi": 0
            })
            
            price = close_p
            current_time += timedelta(minutes=5)
            
        base_price = price # Carry over to next day
        current_date += timedelta(days=1)
        
    df = pd.DataFrame(candles)
    if df.empty:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume", "oi"])
    return df

def fetch_candles_range(client: httpx.Client, token: str, start: date, end: date, depth: int = 1) -> list[dict]:
    """Fetch candles for a token in the date range, recursively bisecting on 400 errors."""
    if depth > 6:
        log.warning("Max bisection depth reached for %s from %s to %s", token, start, end)
        return []

    url = f"https://api.upstox.com/v2/historical-candle/{token}/5minute/{end}/{start}"
    headers = {
        "Authorization": f"Bearer {config.UPSTOX_ACCESS_TOKEN}",
        "Accept": "application/json"
    }

    try:
        resp = client.get(url, headers=headers)
        
        # Handle rate limits
        if resp.status_code == 429:
            log.warning("Upstox API Rate Limit (429). Sleeping 2s...")
            time.sleep(2.0)
            return fetch_candles_range(client, token, start, end, depth)
            
        if resp.status_code == 401:
            log.error("Unauthorized (401). Invalid Upstox Access Token.")
            raise ValueError("Unauthorized 401 API Error")
            
        if resp.status_code == 400 or "Invalid date range" in resp.text:
            # Bisect the range
            delta = (end - start).days
            if delta <= 1:
                log.warning("Cannot bisect range of %d days for %s", delta, token)
                return []
            mid = start + timedelta(days=delta // 2)
            log.info("Bisecting range [%s, %s] -> [%s, %s] & [%s, %s] for %s (depth=%d)", start, end, start, mid, mid + timedelta(days=1), end, token, depth)
            left = fetch_candles_range(client, token, start, mid, depth + 1)
            right = fetch_candles_range(client, token, mid + timedelta(days=1), end, depth + 1)
            return left + right

        resp.raise_for_status()
        res_json = resp.json()
        if res_json.get("status") == "success":
            # Upstox candles are sorted desc (newest first). Return as is.
            candles = res_json.get("data", {}).get("candles", [])
            parsed = []
            for c in candles:
                parsed.append({
                    "timestamp": c[0],
                    "open": float(c[1]),
                    "high": float(c[2]),
                    "low": float(c[3]),
                    "close": float(c[4]),
                    "volume": int(c[5]),
                    "oi": int(c[6])
                })
            return parsed
        else:
            log.warning("Failed response for %s: %s", token, res_json)
            return []

    except Exception as exc:
        log.warning("Exception fetching %s [%s to %s]: %s", token, start, end, exc)
        if isinstance(exc, ValueError) and "Unauthorized" in str(exc):
            raise
        # Attempt to split range in case of general failure
        delta = (end - start).days
        if delta > 1:
            mid = start + timedelta(days=delta // 2)
            left = fetch_candles_range(client, token, start, mid, depth + 1)
            right = fetch_candles_range(client, token, mid + timedelta(days=1), end, depth + 1)
            return left + right
        return []

def run_stock_fetch(months_back: int | None = None) -> dict[str, int]:
    """Orchestrates stock candle fetching for all symbols in the watchlist."""
    publish_event(STAGE, "running", message="Starting stock candle download")
    
    # 1. Load watchlist
    watchlist_path = Path(config.STRATEGY_C_DATA_DIR) / "v4_symbols_hybrid.json"
    if not watchlist_path.exists():
        log.info("Watchlist not found. Building it first...")
        from strategy_c.watchlist.pipeline import run_watchlist_pipeline
        run_watchlist_pipeline()
        
    with open(watchlist_path, "r", encoding="utf-8") as f:
        symbols = json.load(f)

    if not symbols:
        log.error("Empty watchlist symbols. Cannot proceed.")
        publish_event(STAGE, "error", message="Empty watchlist symbols")
        return {"processed": 0, "failed": 0, "mocked": 0}

    # Setup directories
    candles_dir = Path(config.STRATEGY_C_DATA_DIR) / "candles"
    candles_dir.mkdir(parents=True, exist_ok=True)

    mb = months_back or config.STRATEGY_C_MONTHS_BACK
    end_date = date.today()
    start_date = end_date - timedelta(days=30 * mb)
    
    log.info("Stock fetch range: %s to %s (%d months)", start_date, end_date, mb)
    log.info("Upstox Access Token: %s", mask_token(config.UPSTOX_ACCESS_TOKEN))

    # Determine whether to use Live or Mock data
    use_mock = not config.UPSTOX_ACCESS_TOKEN or config.UPSTOX_ACCESS_TOKEN.lower() in ("", "mock", "dummy")
    
    stats = {"processed": 0, "failed": 0, "mocked": 0}
    all_dfs = []
    total_symbols = len(symbols)

    if use_mock:
        log.info("UPSTOX_ACCESS_TOKEN is unconfigured or dummy. Falling back to realistic mock generation.")
        for idx, s in enumerate(symbols, start=1):
            sym = s["symbol"]
            token = s["token"]
            
            publish_event(STAGE, "running", rows_processed=idx, message=f"[MOCK] {sym} ({idx}/{total_symbols})")
            
            df = generate_mock_candles(sym, token, start_date, end_date)
            if not df.empty:
                df.insert(0, "symbol", sym)
                # Save per-symbol CSV
                df.to_csv(candles_dir / f"{sym}.csv", index=False)
                all_dfs.append(df)
                stats["mocked"] += 1
                stats["processed"] += 1
            else:
                stats["failed"] += 1
            time.sleep(0.01) # fast simulation
    else:
        # Live fetch
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            for idx, s in enumerate(symbols, start=1):
                sym = s["symbol"]
                token = s["token"]
                
                publish_event(STAGE, "running", rows_processed=idx, message=f"{sym} ({idx}/{total_symbols})")
                
                # Fetch in 29-day chunks
                current_start = start_date
                symbol_candles = []
                
                try:
                    while current_start <= end_date:
                        current_end = min(current_start + timedelta(days=config.STRATEGY_C_CHUNK_DAYS), end_date)
                        log.info("Fetching %s (%s to %s)", sym, current_start, current_end)
                        
                        chunk_candles = fetch_candles_range(client, token, current_start, current_end)
                        symbol_candles.extend(chunk_candles)
                        
                        current_start = current_end + timedelta(days=1)
                        time.sleep(config.STRATEGY_C_SLEEP_SEC)
                        
                    if symbol_candles:
                        # Sort chronological
                        symbol_candles.sort(key=lambda x: x["timestamp"])
                        df = pd.DataFrame(symbol_candles)
                        df.insert(0, "symbol", sym)
                        df.to_csv(candles_dir / f"{sym}.csv", index=False)
                        all_dfs.append(df)
                        stats["processed"] += 1
                    else:
                        log.warning("No candles fetched for %s", sym)
                        stats["failed"] += 1
                except Exception as exc:
                    log.error("Fatal error fetching live candles for %s: %s", sym, exc)
                    stats["failed"] += 1
                    if "Unauthorized" in str(exc) or "401" in str(exc):
                        publish_event(STAGE, "error", message="Authentication failed. Upstox token likely expired.")
                        raise

    # Combine all candles into a single CSV
    if all_dfs:
        combined = pd.concat(all_dfs, ignore_index=True)
        combined_path = Path(config.STRATEGY_C_DATA_DIR) / "all_candles.csv"
        combined.to_csv(combined_path, index=False)
        log.info("Combined stock candles written to %s (%d rows)", combined_path, len(combined))
        
    publish_event(
        STAGE, 
        "done" if stats["failed"] == 0 else "error", 
        rows_processed=stats["processed"], 
        message=f"Completed. matched={stats['processed']} failed={stats['failed']} mocked={stats['mocked']}"
    )
    
    return stats

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
    run_stock_fetch()
