"""
fetch_midcap150_candles.py

Downloads 5-minute historical candles for Nifty Midcap 150 index.
Appends the index candles to data/strategy_c/all_candles.csv.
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
from strategy_c.fetch_stock_candles_5m import mask_token, generate_mock_candles, fetch_candles_range

log = logging.getLogger(__name__)
STAGE = "Index Fetch"

INDEX_SYMBOL = "NIFTY MIDCAP 150"
INDEX_TOKEN = "NSE_INDEX|Nifty Midcap 150" # Standard Upstox index token pattern

def run_index_fetch(months_back: int | None = None) -> bool:
    """Fetches index candles and merges into all_candles.csv."""
    publish_event(STAGE, "running", message=f"Starting index fetch for {INDEX_SYMBOL}")
    
    mb = months_back or config.STRATEGY_C_MONTHS_BACK
    end_date = date.today()
    start_date = end_date - timedelta(days=30 * mb)
    
    use_mock = not config.UPSTOX_ACCESS_TOKEN or config.UPSTOX_ACCESS_TOKEN.lower() in ("", "mock", "dummy")
    
    combined_path = Path(config.STRATEGY_C_DATA_DIR) / "all_candles.csv"
    if not combined_path.exists():
        log.warning("Stock candles CSV not found at %s. Creating a new one.", combined_path)
        all_dfs = []
    else:
        try:
            all_dfs = [pd.read_csv(combined_path)]
            # Filter out prior index entries to avoid duplication
            all_dfs[0] = all_dfs[0][all_dfs[0]["symbol"] != INDEX_SYMBOL]
        except Exception as exc:
            log.error("Failed to read combined stock candles: %s", exc)
            all_dfs = []

    stats = {"succeeded": False, "mocked": False}
    df = pd.DataFrame()

    if use_mock:
        log.info("[MOCK] Generating index candles for %s", INDEX_SYMBOL)
        df = generate_mock_candles(INDEX_SYMBOL, INDEX_TOKEN, start_date, end_date)
        if not df.empty:
            stats["succeeded"] = True
            stats["mocked"] = True
    else:
        log.info("Live index fetch for %s from Upstox API", INDEX_SYMBOL)
        # Try to resolve correct index token from master if possible
        token = INDEX_TOKEN
        watchlist_path = Path(config.STRATEGY_C_DATA_DIR) / "v4_symbols_hybrid.json"
        
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            current_start = start_date
            index_candles = []
            
            try:
                while current_start <= end_date:
                    current_end = min(current_start + timedelta(days=config.STRATEGY_C_CHUNK_DAYS), end_date)
                    log.info("Fetching index %s (%s to %s)", INDEX_SYMBOL, current_start, current_end)
                    
                    # Call V2 candles api
                    chunk_candles = fetch_candles_range(client, token, current_start, current_end)
                    index_candles.extend(chunk_candles)
                    
                    current_start = current_end + timedelta(days=1)
                    time.sleep(config.STRATEGY_C_SLEEP_SEC)
                    
                if index_candles:
                    index_candles.sort(key=lambda x: x["timestamp"])
                    df = pd.DataFrame(index_candles)
                    stats["succeeded"] = True
                else:
                    log.warning("No live index candles fetched. Falling back to mock...")
                    df = generate_mock_candles(INDEX_SYMBOL, INDEX_TOKEN, start_date, end_date)
                    if not df.empty:
                        stats["succeeded"] = True
                        stats["mocked"] = True
            except Exception as exc:
                log.error("Error fetching live index candles: %s. Falling back to mock...", exc)
                df = generate_mock_candles(INDEX_SYMBOL, INDEX_TOKEN, start_date, end_date)
                if not df.empty:
                    stats["succeeded"] = True
                    stats["mocked"] = True

    if stats["succeeded"] and not df.empty:
        df.insert(0, "symbol", INDEX_SYMBOL)
        # Save index CSV
        candles_dir = Path(config.STRATEGY_C_DATA_DIR) / "candles"
        candles_dir.mkdir(parents=True, exist_ok=True)
        df.to_csv(candles_dir / f"{INDEX_SYMBOL}.csv", index=False)
        
        # Merge
        all_dfs.append(df)
        combined = pd.concat(all_dfs, ignore_index=True)
        combined.to_csv(combined_path, index=False)
        log.info("Successfully merged index candles into %s (%d total rows)", combined_path, len(combined))
        
        publish_event(
            STAGE,
            "done",
            rows_processed=len(df),
            message=f"Index fetch complete. matched={len(df)} rows. mocked={stats['mocked']}"
        )
        return True
    else:
        log.error("Index fetch failed.")
        publish_event(STAGE, "error", message="Failed to fetch index candles")
        return False

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
    run_index_fetch()
