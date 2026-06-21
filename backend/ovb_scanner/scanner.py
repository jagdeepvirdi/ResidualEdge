"""
Omitted Variable Bias (OVB) Scanner.

Short-form:  r_i = α + β^s · r_nifty + ε
Long-form:   r_i = α + β^l · r_nifty + γ · r_sector + δ₁ · Δvix + δ₂ · r_fx + ε

OVB = β^s − β^l  (bias in the Nifty β from omitting sector/macro controls)

Rolling windows of OVB_WINDOW_DAYS with OVB_STEP_DAYS step.
Results stored in ovb_results; flagged=True when |OVB| > OVB_FLAG_THRESHOLD.
"""
import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import adjusted_prices, equities, macro_data, ovb_results
from db.upsert import upsert_rows
from ingestion.macro_fetcher import SECTOR_TO_MACRO

log = logging.getLogger(__name__)

OVB_STEP_DAYS = 21  # ~monthly step between rolling windows


def _load_asset_returns(sym: str) -> pd.Series:
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(adjusted_prices.c.trade_date, adjusted_prices.c.close_adj)
            .where(adjusted_prices.c.symbol == sym)
            .order_by(adjusted_prices.c.trade_date)
        ).fetchall()
    if not rows:
        return pd.Series(dtype=float)
    df = pd.DataFrame(rows, columns=["trade_date", "close_adj"])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    s = df.set_index("trade_date")["close_adj"].astype(float)
    return s.pct_change().dropna()


def _load_macro_returns(ticker: str) -> pd.Series:
    with get_engine().connect() as conn:
        rows = conn.execute(
            select(macro_data.c.trade_date, macro_data.c.daily_return)
            .where(macro_data.c.ticker == ticker)
            .order_by(macro_data.c.trade_date)
        ).fetchall()
    if not rows:
        return pd.Series(dtype=float)
    df = pd.DataFrame(rows, columns=["trade_date", "daily_return"])
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df.set_index("trade_date")["daily_return"].astype(float).dropna()


def _classify_regime(nifty_window: np.ndarray) -> str:
    cumret = float(np.nansum(nifty_window))
    if cumret > 0.15:
        return "bull"
    if cumret < -0.10:
        return "bear"
    return "sideways"


def _rolling_ovb(
    asset_r:  np.ndarray,
    nifty_r:  np.ndarray,
    macro_r:  np.ndarray,   # shape (T, K); may contain NaN columns
    window:   int,
    step:     int,
    threshold: float,
) -> list[dict]:
    T = len(asset_r)
    results: list[dict] = []

    for end in range(window, T + 1, step):
        start = end - window
        r_a = asset_r[start:end]
        r_n = nifty_r[start:end]
        r_m = macro_r[start:end]

        ones = np.ones(window)

        # Short-form: [1, nifty]
        X_s = np.column_stack([ones, r_n])
        try:
            coef_s, *_ = np.linalg.lstsq(X_s, r_a, rcond=None)
        except np.linalg.LinAlgError:
            continue
        beta_short = float(coef_s[1])

        # Long-form: [1, nifty, valid_macro_cols]
        valid_cols = [r_m[:, i] for i in range(r_m.shape[1])
                      if not np.all(np.isnan(r_m[:, i]))]
        X_l = np.column_stack([ones, r_n] + valid_cols) if valid_cols else X_s

        try:
            coef_l, *_ = np.linalg.lstsq(X_l, r_a, rcond=None)
        except np.linalg.LinAlgError:
            continue
        beta_long = float(coef_l[1])

        ovb = beta_short - beta_long
        results.append({
            "window_end_idx": end - 1,
            "beta_short":     beta_short,
            "beta_long":      beta_long,
            "ovb":            ovb,
            "regime":         _classify_regime(r_n),
            "flagged":        abs(ovb) > threshold,
        })

    return results


def run_ovb_scan(symbols: list[str] | None = None) -> int:
    engine   = get_engine()
    window   = config.OVB_WINDOW_DAYS
    threshold = config.OVB_FLAG_THRESHOLD
    now      = datetime.now(tz=timezone.utc)
    total    = 0

    # Load shared macro series once
    nifty_r = _load_macro_returns("^NSEI")
    vix_r   = _load_macro_returns("^INDIAVIX")
    fx_r    = _load_macro_returns("USDINR=X")

    with engine.connect() as conn:
        query = select(equities.c.symbol, equities.c.sector)
        if symbols:
            query = query.where(equities.c.symbol.in_(symbols))
        sym_sector = [(r.symbol, r.sector) for r in conn.execute(query).fetchall()]

    for sym, sector in sym_sector:
        sector_ticker = SECTOR_TO_MACRO.get(sector or "", "^NSEI")
        sector_r = _load_macro_returns(sector_ticker)

        asset_r = _load_asset_returns(sym)
        if len(asset_r) < window + 10:
            log.debug("Skipping %s — only %d rows (need %d)", sym, len(asset_r), window + 10)
            continue

        # Align on common dates; drop rows missing asset or nifty
        combined = pd.DataFrame({
            "asset":  asset_r,
            "nifty":  nifty_r,
            "sector": sector_r,
            "vix":    vix_r,
            "fx":     fx_r,
        }).dropna(subset=["asset", "nifty"])

        if len(combined) < window + 10:
            continue

        dates    = combined.index.tolist()
        a_arr    = combined["asset"].to_numpy(dtype=float)
        n_arr    = combined["nifty"].to_numpy(dtype=float)
        macro_arr = combined[["sector", "vix", "fx"]].to_numpy(dtype=float)

        window_results = _rolling_ovb(a_arr, n_arr, macro_arr, window, OVB_STEP_DAYS, threshold)
        if not window_results:
            continue

        out_rows: list[dict] = []
        for wr in window_results:
            dt = dates[wr["window_end_idx"]]
            out_rows.append({
                "symbol":      sym,
                "window_end":  dt.date() if hasattr(dt, "date") else dt,
                "window_days": window,
                "beta_short":  round(wr["beta_short"], 6),
                "beta_long":   round(wr["beta_long"],  6),
                "ovb":         round(wr["ovb"],        6),
                "flagged":     bool(wr["flagged"]),
                "regime":      wr["regime"],
                "computed_at": now,
            })

        with engine.begin() as conn:
            upsert_rows(
                conn, ovb_results, out_rows,
                conflict_cols=["symbol", "window_end", "window_days"],
                update_cols=["beta_short", "beta_long", "ovb", "flagged", "regime", "computed_at"],
            )
        total += len(out_rows)

        flagged = sum(1 for r in out_rows if r["flagged"])
        if flagged:
            log.warning("OVB: %s — %d/%d windows flagged (|OVB| > %.2f)",
                        sym, flagged, len(out_rows), threshold)

    log.info("run_ovb_scan: %d window results written", total)
    return total
