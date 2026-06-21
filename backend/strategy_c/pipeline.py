"""
pipeline.py

Main orchestrator for Strategy C (JARVIS) pipeline.
Runs Watchlist Load -> Stock Fetch -> Index Fetch -> Sweep -> Robustness Check -> Report Ready.
Emits SSE pipeline updates.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import config
from publisher import publish_event
from strategy_c.watchlist.pipeline import run_watchlist_pipeline
from strategy_c.fetch_stock_candles_5m import run_stock_fetch
from strategy_c.fetch_midcap150_candles import run_index_fetch
from strategy_c.optuna_sweep import run_optuna_sweep

log = logging.getLogger(__name__)

def run_strategy_c_pipeline() -> bool:
    """Orchestrates all phases of Strategy C (JARVIS) backtester and sweeps."""
    log.info("Strategy C Pipeline: Starting intraday backtest pipeline")
    
    # 1. Watchlist Load
    try:
        run_watchlist_pipeline()
    except Exception as exc:
        log.error("Watchlist Load stage failed: %s", exc)
        return False
        
    # 2. Stock Fetch
    try:
        run_stock_fetch()
    except Exception as exc:
        log.error("Stock Fetch stage failed: %s", exc)
        return False
        
    # 3. Index Fetch
    try:
        run_index_fetch()
    except Exception as exc:
        log.error("Index Fetch stage failed: %s", exc)
        return False
        
    # 4. Optuna Sweep
    publish_event("Sweep (Walk-Forward)", "running", message="Initializing Optuna study")
    try:
        summary = run_optuna_sweep()
        if not summary:
            publish_event("Sweep (Walk-Forward)", "error", message="Sweep returned empty summary")
            return False
    except Exception as exc:
        log.error("Optuna Sweep stage failed: %s", exc)
        publish_event("Sweep (Walk-Forward)", "error", message=str(exc))
        return False

    # 5. Robustness check is done inside run_optuna_sweep, but we report it as a distinct stage
    publish_event("Robustness Check", "running", message="Running parameter perturbation checks")
    try:
        best_cfg = summary["best_config"]
        label = best_cfg["robustness_label"]
        msg = f"MC Lower band: {best_cfg['mc_lower_win_days']}% | Benchmark: {best_cfg['null_rate']}%"
        
        publish_event(
            "Robustness Check",
            "done" if label == "Best Config" else "error",
            message=f"Category: {label} | {msg}"
        )
    except Exception as exc:
        log.error("Robustness check stage failed: %s", exc)
        publish_event("Robustness Check", "error", message=str(exc))
        return False

    # 6. Report Ready
    publish_event("Report Ready", "done", message="Excel workbook and companion raw CSV generated successfully")
    log.info("Strategy C Pipeline: Successfully completed all stages")
    return True

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s"
    )
    run_strategy_c_pipeline()
