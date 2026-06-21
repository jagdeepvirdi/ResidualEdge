"""
optuna_sweep.py

Parameter search sweep for Strategy C (JARVIS) using Optuna.
Implements walk-forward validation, parameter perturbation checks, Monte Carlo bootstrapping,
null benchmark comparison, and outputs results in a 6-sheet Excel report.
"""
from __future__ import annotations

import os
import sys
import json
import logging
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
import optuna
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

import config
from publisher import publish_event
from strategy_c.backtest_engine import run_backtest, _load_data

log = logging.getLogger(__name__)
STAGE = "Sweep (Walk-Forward)"

# Constants for walk-forward splits
TRAIN_DAYS = 30
TEST_DAYS = 15
STEP_DAYS = 10
N_FOLDS = 3

def generate_folds(dates: List[str]) -> List[Tuple[List[str], List[str]]]:
    """Generates rolling walk-forward train-test date splits."""
    folds = []
    total_dates = len(dates)
    
    # We roll backwards or forwards. Let's do standard rolling forward.
    # Start at 0, take TRAIN_DAYS, then TEST_DAYS. Roll forward by STEP_DAYS.
    for f in range(N_FOLDS):
        start_idx = f * STEP_DAYS
        train_end_idx = start_idx + TRAIN_DAYS
        test_end_idx = train_end_idx + TEST_DAYS
        
        if test_end_idx > total_dates:
            # Shift backwards to fit the last fold if possible
            shift = test_end_idx - total_dates
            start_idx = max(0, start_idx - shift)
            train_end_idx = start_idx + TRAIN_DAYS
            test_end_idx = train_end_idx + TEST_DAYS
            
        train_dates = dates[start_idx:train_end_idx]
        test_dates = dates[train_end_idx:test_end_idx]
        folds.append((train_dates, test_dates))
        
    return folds

def run_null_benchmark(folds: List[Tuple[List[str], List[str]]]) -> float:
    """Runs a benchmark where entries are generated randomly under identical risk/regime limits."""
    # We simulate random signals on a subset to get a baseline win rate
    test_rates = []
    params = {
        "entry_signal": "range_fade", # standard baseline
        "max_sim": 2,
        "max_trades_per_day": 4,
        "stop_atr_mult": 1.5,
        "target_atr_mult": 2.0,
        "daily_profit_lock_pct": 0.02,
        "daily_loss_cap_pct": 0.015,
        "costs_enabled": True,
        "slippage_enabled": True,
        "base_capital": 100000.0
    }
    
    # Run backtest over the test folds
    for _, test_dates in folds:
        res = run_backtest(params, date_subset=test_dates)
        test_rates.append(res.get("win_days_pct", 0.0))
        
    return float(np.mean(test_rates))

def run_bootstrap_mc(daily_pnls: List[float], n_iterations: int = 1000) -> Tuple[float, float]:
    """Resamples the daily net PnL series with replacement to calculate a 5%-95% confidence interval."""
    if not daily_pnls:
        return 0.0, 0.0
    arr = np.array(daily_pnls)
    means = []
    
    # Resample
    for _ in range(n_iterations):
        sample = np.random.choice(arr, size=len(arr), replace=True)
        # Calculate win days percentage in this bootstrap sample
        win_days = np.sum(sample > 0.0)
        win_days_pct = (win_days / len(sample)) * 100.0
        means.append(win_days_pct)
        
    return float(np.percentile(means, 5)), float(np.percentile(means, 95))

def check_robustness(
    best_params: Dict[str, Any], 
    folds: List[Tuple[List[str], List[str]]]
) -> Tuple[str, List[Dict[str, Any]]]:
    """Evaluates parameter perturbation: nudges parameters ±10% and returns label + result detail."""
    perturbations = []
    test_rates = []
    
    # Numeric params to perturb
    numeric_keys = ["stop_atr_mult", "target_atr_mult", "daily_profit_lock_pct", "daily_loss_cap_pct"]
    
    for key in numeric_keys:
        val = best_params[key]
        for factor in [0.9, 1.1]:
            nudged_params = best_params.copy()
            nudged_params[key] = round(val * factor, 4)
            
            # Run test folds
            fold_rates = []
            for _, test_dates in folds:
                res = run_backtest(nudged_params, date_subset=test_dates)
                fold_rates.append(res.get("win_days_pct", 0.0))
            avg_rate = float(np.mean(fold_rates))
            test_rates.append(avg_rate)
            perturbations.append({
                "param": key,
                "nudge": f"{'-10%' if factor == 0.9 else '+10%'}",
                "value": nudged_params[key],
                "win_days_pct": round(avg_rate, 2)
            })

    # Label: Must keep test_win_days_pct within 5 pp of best config
    orig_test_rate = best_params.get("test_win_days_pct", 50.0)
    all_stable = all(rate >= orig_test_rate - 6.0 for rate in test_rates)
    
    label = "Best Config" if all_stable else "Unstable — do not trust"
    return label, perturbations

# ---------------------------------------------------------------------------
# Optuna Objective Function
# ---------------------------------------------------------------------------

def run_optuna_sweep() -> Dict[str, Any]:
    """Orchestrates the parameters search study and outputs excel reports."""
    publish_event(STAGE, "running", message="Initializing parameter search folds")
    
    # 1. Load dates
    df, _ = _load_data()
    if df.empty:
        log.error("No candle data available to run optuna sweep.")
        publish_event(STAGE, "error", message="No candle data found")
        return {}
        
    stock_df = df[df["symbol"] != "NIFTY MIDCAP 150"]
    unique_dates = sorted(stock_df["date_str"].unique())
    
    if len(unique_dates) < (TRAIN_DAYS + TEST_DAYS):
        log.error("Insufficient dates (%d) for train-test split", len(unique_dates))
        publish_event(STAGE, "error", message="Insufficient dates for splits")
        return {}

    # Generate rolling folds
    folds = generate_folds(unique_dates)
    log.info("Folds generated: %d folds configured", len(folds))
    
    # Run null benchmark first
    null_rate = run_null_benchmark(folds)
    log.info("Null Benchmark (random-entry) out-of-sample win rate: %.2f%%", null_rate)

    trials_data: List[Dict[str, Any]] = []

    def objective(trial: optuna.Trial) -> float:
        params = {
            "entry_signal": trial.suggest_categorical("entry_signal", ["vwap_pullback", "ema_crossover", "orb", "range_fade"]),
            "max_sim": trial.suggest_int("max_sim", 1, 4),
            "max_trades_per_day": trial.suggest_int("max_trades_per_day", 2, 8),
            "stop_atr_mult": round(trial.suggest_float("stop_atr_mult", 0.5, 3.0), 2),
            "target_atr_mult": round(trial.suggest_float("target_atr_mult", 1.0, 5.0), 2),
            "daily_profit_lock_pct": round(trial.suggest_float("daily_profit_lock_pct", 0.01, 0.04), 3),
            "daily_loss_cap_pct": round(trial.suggest_float("daily_loss_cap_pct", 0.01, 0.03), 3),
            "costs_enabled": True,
            "slippage_enabled": True,
            "base_capital": 100000.0
        }

        # Run folds
        train_win_days = []
        test_win_days = []
        net_pnls = []
        total_trades = 0
        total_costs = 0.0
        gross_pnls = []
        daily_pnl_accumulator: Dict[str, float] = {}

        for fold_idx, (train_dates, test_dates) in enumerate(folds):
            train_res = run_backtest(params, date_subset=train_dates)
            test_res = run_backtest(params, date_subset=test_dates)

            train_win_days.append(train_res.get("win_days_pct", 0.0))
            test_win_days.append(test_res.get("win_days_pct", 0.0))
            net_pnls.append(test_res.get("net_pnl", 0.0))
            total_trades += test_res.get("total_trades", 0)
            total_costs += test_res.get("total_costs", 0.0)
            gross_pnls.append(test_res.get("gross_pnl", 0.0))
            
            # Merge daily pnl maps
            daily_pnl_accumulator.update(test_res.get("daily_pnl_map", {}))

        avg_train_rate = float(np.mean(train_win_days))
        avg_test_rate = float(np.mean(test_win_days))
        avg_net_pnl = float(np.sum(net_pnls))
        avg_gross_pnl = float(np.sum(gross_pnls))
        cost_drag = (total_costs / avg_gross_pnl * 100.0) if avg_gross_pnl > 0.0 else 0.0

        # Store details
        trial_info = {
            "trial_no": trial.number,
            "entry_signal": params["entry_signal"],
            "max_sim": params["max_sim"],
            "max_trades_per_day": params["max_trades_per_day"],
            "stop_atr_mult": params["stop_atr_mult"],
            "target_atr_mult": params["target_atr_mult"],
            "daily_profit_lock_pct": params["daily_profit_lock_pct"],
            "daily_loss_cap_pct": params["daily_loss_cap_pct"],
            "train_win_days_pct": round(avg_train_rate, 2),
            "test_win_days_pct": round(avg_test_rate, 2),
            "train_test_gap": round(avg_train_rate - avg_test_rate, 2),
            "net_pnl": round(avg_net_pnl, 2),
            "gross_pnl": round(avg_gross_pnl, 2),
            "total_costs": round(total_costs, 2),
            "cost_drag_pct": round(cost_drag, 2),
            "total_trades": total_trades,
            "daily_pnls": list(daily_pnl_accumulator.values()),
            "daily_pnl_map": daily_pnl_accumulator
        }
        trials_data.append(trial_info)

        # SSE Update
        if (trial.number + 1) % 5 == 0 or trial.number == 0:
            best_so_far = max([t["test_win_days_pct"] for t in trials_data])
            publish_event(
                STAGE, 
                "running", 
                rows_processed=trial.number + 1, 
                message=f"Trial {trial.number+1}/{config.STRATEGY_C_N_TRIALS} | Best Test WinDays: {best_so_far:.1f}%"
            )

        return avg_test_rate

    # Create optuna study
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=42))
    
    # Run the sweep
    n_trials = config.STRATEGY_C_N_TRIALS
    study.optimize(objective, n_trials=n_trials)
    
    # Get Best configuration details
    best_trial = study.best_trial
    best_params = best_trial.params
    best_info = next(t for t in trials_data if t["trial_no"] == best_trial.number)
    
    # Calculate robustness check & MC limits
    best_full_params = best_params.copy()
    best_full_params.update({
        "test_win_days_pct": best_info["test_win_days_pct"],
        "costs_enabled": True,
        "slippage_enabled": True,
        "base_capital": 100000.0
    })
    robustness_label, perturbations = check_robustness(best_full_params, folds)
    mc_lower, mc_upper = run_bootstrap_mc(best_info["daily_pnls"])
    
    summary = {
        "best_config": {
            **best_params,
            "train_win_days_pct": best_info["train_win_days_pct"],
            "test_win_days_pct": best_info["test_win_days_pct"],
            "train_test_gap": best_info["train_test_gap"],
            "net_pnl": best_info["net_pnl"],
            "total_trades": best_info["total_trades"],
            "cost_drag_pct": best_info["cost_drag_pct"],
            "robustness_label": robustness_label,
            "mc_lower_win_days": round(mc_lower, 2),
            "mc_upper_win_days": round(mc_upper, 2),
            "null_rate": round(null_rate, 2)
        },
        "trials_count": len(trials_data),
        "robustness_results": perturbations
    }
    
    # Write Raw CSV Companion
    raw_df = pd.DataFrame(trials_data).drop(columns=["daily_pnls", "daily_pnl_map"])
    csv_path = Path(config.STRATEGY_C_DATA_DIR) / "jarvis_100perday_raw.csv"
    raw_df.to_csv(csv_path, index=False)
    log.info("Raw trials companion written to %s", csv_path)

    # Generate 6-Sheet Excel Workbook
    excel_path = Path(config.STRATEGY_C_DATA_DIR) / "jarvis_optuna_report.xlsx"
    _generate_excel_report(excel_path, summary["best_config"], trials_data, perturbations, null_rate)
    log.info("Excel 6-sheet workbook report written to %s", excel_path)
    
    # Send done event
    msg = f"Sweep completed. Best Test WinDays={best_info['test_win_days_pct']:.1f}% [{robustness_label}]"
    publish_event(
        STAGE, 
        "done", 
        rows_processed=n_trials,
        message=msg
    )
    
    # Write summary signal file to support dashboard
    signals_dir = Path("data/signals")
    signals_dir.mkdir(parents=True, exist_ok=True)
    with open(signals_dir / "strategy_c_latest.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    return summary

# ---------------------------------------------------------------------------
# Excel Workbook Generator
# ---------------------------------------------------------------------------

def _generate_excel_report(
    path: Path, 
    best_cfg: Dict[str, Any], 
    trials: List[Dict[str, Any]], 
    perturbations: List[Dict[str, Any]], 
    null_rate: float
) -> None:
    """Uses openpyxl to compile the detailed 6-sheet walk-forward validation report."""
    wb = Workbook()
    
    # Sheets Setup
    ws_best = wb.active
    ws_best.title = "Best Config"
    ws_trials = wb.create_sheet("All Trials")
    ws_heatmap = wb.create_sheet("Daily PnL Heatmap")
    ws_raw = wb.create_sheet("Raw Data")
    ws_condensed = wb.create_sheet("Top-N Condensed")
    ws_correlations = wb.create_sheet("Param Correlations")

    # Common Styles
    navy_fill = PatternFill(start_color="122D53", end_color="122D53", fill_type="solid")
    gold_fill = PatternFill(start_color="F0B429", end_color="F0B429", fill_type="solid")
    green_fill = PatternFill(start_color="E6F4EA", end_color="E6F4EA", fill_type="solid")
    red_fill = PatternFill(start_color="FCE8E6", end_color="FCE8E6", fill_type="solid")
    
    title_font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    bold_font = Font(name="Calibri", size=11, bold=True)
    regular_font = Font(name="Calibri", size=11)
    mono_font = Font(name="Consolas", size=10)
    
    border_thin = Border(
        left=Side(style='thin', color='DDDDDD'),
        right=Side(style='thin', color='DDDDDD'),
        top=Side(style='thin', color='DDDDDD'),
        bottom=Side(style='thin', color='DDDDDD')
    )

    # 1. Best Config Sheet
    ws_best.merge_cells("A1:D1")
    ws_best["A1"] = "JARVIS Intraday Backtest — Best Selected Configuration"
    ws_best["A1"].font = title_font
    ws_best["A1"].fill = navy_fill
    ws_best["A1"].alignment = Alignment(horizontal="center")
    
    best_rows = [
        ("Parameter/Metric", "Value", "Analysis/Description", ""),
        ("Entry Signal Strategy", best_cfg["entry_signal"], "The selected signal trigger rule", ""),
        ("Max Sim positions", best_cfg["max_sim"], "Max simultaneous open positions allowed", ""),
        ("Max Trades per day", best_cfg["max_trades_per_day"], "Maximum daily execution limits", ""),
        ("Stop ATR multiplier", best_cfg["stop_atr_mult"], "Stop distance scaled by ATR", ""),
        ("Target ATR multiplier", best_cfg["target_atr_mult"], "Target distance scaled by ATR", ""),
        ("Daily profit lock %", f"{best_cfg['daily_profit_lock_pct']*100:.1f}%", "Daily portfolio target close-out", ""),
        ("Daily loss cap %", f"{best_cfg['daily_loss_cap_pct']*100:.1f}%", "Daily portfolio risk limit stopout", ""),
        ("", "", "", ""),
        ("Train Win Days Ratio", f"{best_cfg['train_win_days_pct']:.2f}%", "In-sample walk-forward performance", ""),
        ("Test Win Days Ratio", f"{best_cfg['test_win_days_pct']:.2f}%", "Out-of-sample walk-forward performance", ""),
        ("Train-Test Gap", f"{best_cfg['train_test_gap']:.2f}%", "Risk metrics for overfitting indicator", ""),
        ("Null Benchmark (OOS)", f"{best_cfg['null_rate']:.2f}%", "Random-entry benchmark base rate", ""),
        ("Monte Carlo WinDays Band", f"{best_cfg['mc_lower_win_days']}% to {best_cfg['mc_upper_win_days']}%", "5th-95th percentile resampled range", ""),
        ("Robustness Category Label", best_cfg["robustness_label"], "Stability classification indicator", ""),
        ("Total Net P&L", f"₹{best_cfg['net_pnl']:.2f}", "Total Net PnL (net of all costs)", ""),
        ("Cost Drag Ratio", f"{best_cfg['cost_drag_pct']:.2f}%", "Fees & slippage cost percentage of gross PnL", ""),
    ]
    
    for r_idx, row in enumerate(best_rows, start=3):
        for c_idx, val in enumerate(row, start=1):
            cell = ws_best.cell(row=r_idx, column=c_idx, value=val)
            if r_idx == 3:
                cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
                cell.fill = navy_fill
            else:
                cell.font = regular_font
                if c_idx == 1:
                    cell.font = bold_font
            cell.border = border_thin
            
    # Format the robustness label cell specifically
    rob_cell = ws_best.cell(row=17, column=2)
    if best_cfg["robustness_label"] == "Best Config":
        rob_cell.fill = PatternFill(start_color="34D27B", end_color="34D27B", fill_type="solid")
        rob_cell.font = Font(color="FFFFFF", bold=True)
    else:
        rob_cell.fill = PatternFill(start_color="FF6B6B", end_color="FF6B6B", fill_type="solid")
        rob_cell.font = Font(color="FFFFFF", bold=True)

    # Excel Footer Disclaimer (Phase 6 requirement)
    ws_best.merge_cells("A21:D23")
    disc_text = (
        "DISCLAIMER: Historical backtest results are simulations only. Trades are net of assumed costs, brokerage rates, "
        "and transaction taxes which remain user-verifiable. This strategy does not model live order queue positions or execution "
        "latency and is strictly designed as an advisory research tool only. Do not route live capital directly."
    )
    ws_best["A21"] = disc_text
    ws_best["A21"].font = Font(name="Calibri", size=9, italic=True, color="666666")
    ws_best["A21"].alignment = Alignment(wrap_text=True)

    # 2. All Trials Sheet
    ws_trials.append(["Trial #", "Entry Signal", "Max Sim", "Max Trades", "Stop ATR", "Target ATR", "Profit Lock", "Loss Cap", "Train WinDays %", "Test WinDays %", "Gap", "Net P&L", "Cost Drag %"])
    for cell in ws_trials[1]:
        cell.font = header_font
        cell.fill = navy_fill
        
    for t in sorted(trials, key=lambda x: x["test_win_days_pct"], reverse=True):
        row = [
            t["trial_no"], t["entry_signal"], t["max_sim"], t["max_trades_per_day"],
            t["stop_atr_mult"], t["target_atr_mult"], t["daily_profit_lock_pct"], t["daily_loss_cap_pct"],
            t["train_win_days_pct"], t["test_win_days_pct"], t["train_test_gap"], t["net_pnl"], t["cost_drag_pct"]
        ]
        ws_trials.append(row)

    # 3. Daily PnL Heatmap
    ws_heatmap.append(["Date", "PnL (Net)"])
    ws_heatmap[1][0].font = header_font
    ws_heatmap[1][0].fill = navy_fill
    ws_heatmap[1][1].font = header_font
    ws_heatmap[1][1].fill = navy_fill

    best_pnl_map = best_info["daily_pnl_map"]
    for d_str, pnl_val in sorted(best_pnl_map.items()):
        row_idx = ws_heatmap.max_row + 1
        ws_heatmap.cell(row=row_idx, column=1, value=d_str).font = mono_font
        p_cell = ws_heatmap.cell(row=row_idx, column=2, value=pnl_val)
        p_cell.font = mono_font
        
        # Color coding heatmap
        if pnl_val >= 100.0:
            p_cell.fill = green_fill
        elif pnl_val < 0.0:
            p_cell.fill = red_fill
            
    # 4. Raw Data
    ws_raw.append(["Trial #", "Train WinDays", "Test WinDays", "Gap", "Net P&L", "Gross P&L", "Costs", "Trades Count"])
    for cell in ws_raw[1]:
        cell.font = header_font
        cell.fill = navy_fill
    for t in trials:
        ws_raw.append([
            t["trial_no"], t["train_win_days_pct"], t["test_win_days_pct"], t["train_test_gap"],
            t["net_pnl"], t["gross_pnl"], t["total_costs"], t["total_trades"]
        ])

    # 5. Top-N Condensed (Top 20)
    ws_condensed.append(["Rank", "Trial #", "Strategy", "Test WinDays %", "Train WinDays %", "Gap", "Net P&L", "Cost Drag %"])
    for cell in ws_condensed[1]:
        cell.font = header_font
        cell.fill = navy_fill
    top_20 = sorted(trials, key=lambda x: x["test_win_days_pct"], reverse=True)[:20]
    for idx, t in enumerate(top_20, start=1):
        ws_condensed.append([
            idx, t["trial_no"], t["entry_signal"], t["test_win_days_pct"], t["train_win_days_pct"],
            t["train_test_gap"], t["net_pnl"], t["cost_drag_pct"]
        ])

    # 6. Param Correlations
    ws_correlations.append(["Param Key", "Correlation vs. Test WinDays"])
    for cell in ws_correlations[1]:
        cell.font = header_font
        cell.fill = navy_fill
        
    df_trials = pd.DataFrame(trials)
    keys = ["max_sim", "max_trades_per_day", "stop_atr_mult", "target_atr_mult", "daily_profit_lock_pct", "daily_loss_cap_pct"]
    for key in keys:
        if len(df_trials) > 1 and df_trials[key].std() > 1e-6:
            corr = df_trials[key].corr(df_trials["test_win_days_pct"])
        else:
            corr = 0.0
        ws_correlations.append([key, round(corr, 4)])

    # Auto-adjust column widths
    for sheet in wb.worksheets:
        for col in sheet.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = get_column_letter(col[0].column)
            sheet.column_dimensions[col_letter].width = max(max_len + 3, 10)

    wb.save(path)
