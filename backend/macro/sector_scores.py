"""
Macro Policy-X Sector Scoring Module.

Scores each NSE sector on a scale of 0 to 10:
  - RBI Repo Stance: 4 pts
  - Union Budget Capex: 3 pts
  - PLI Scheme Active: 2 pts
  - Trailing 3-month Sector Index Momentum Z-Score: 1 pt

Outputs results to data/signals/sector_regime.json.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TypedDict

import numpy as np
import pandas as pd
from sqlalchemy import select

from db.connection import get_engine
from db.models import macro_data
from ingestion.macro_fetcher import SECTOR_TO_MACRO
from publisher import publish_event

log = logging.getLogger(__name__)

_POLICY_PATH = Path(__file__).parents[2] / "data" / "config" / "macro_policy.json"
_REGIME_PATH = Path("data/signals/sector_regime.json")


class SectorScore(TypedDict):
    score: int
    label: str
    rbi_pts: int
    budget_pts: int
    pli_pts: int
    momentum_pts: int


def _compute_momentum_pts(ticker: str) -> tuple[int, float]:
    """
    Fetch history for ticker and calculate trailing 3m momentum z-score.
    Returns (pts, z_score).
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            rows = conn.execute(
                select(macro_data.c.trade_date, macro_data.c.close)
                .where(macro_data.c.ticker == ticker)
                .order_by(macro_data.c.trade_date.desc())
                .limit(252)
            ).fetchall()

        if len(rows) < 100:
            log.warning(
                "Insufficient data for macro ticker %s (%d rows)", ticker, len(rows)
            )
            return 0, 0.0

        # Convert to pandas series in chronological order
        df = pd.DataFrame(rows, columns=["trade_date", "close"])
        df["close"] = df["close"].astype(float)
        df = df.iloc[::-1].reset_index(drop=True)

        closes = df["close"].values
        # Trailing 3m momentum (63 trading days)
        # Momentum = close_t / close_{t-63} - 1
        window = 63
        if len(closes) <= window:
            return 0, 0.0

        mom_history = []
        for i in range(window, len(closes)):
            mom = closes[i] / closes[i - window] - 1.0
            mom_history.append(mom)

        if len(mom_history) < 10:
            return 0, 0.0

        current_mom = mom_history[-1]
        mean_mom = float(np.mean(mom_history))
        std_mom = float(np.std(mom_history))

        if std_mom > 1e-6:
            z_score = (current_mom - mean_mom) / std_mom
        else:
            z_score = 0.0

        # If z-score is positive, award 1 pt
        pts = 1 if z_score > 0.0 else 0
        return pts, z_score
    except Exception as exc:
        log.warning("Failed to compute momentum for %s: %s", ticker, exc)
        return 0, 0.0


def compute_sector_scores() -> dict[str, dict]:
    """
    Computes sector scores based on macro policy config and trailing index momentum.
    Saves results to data/signals/sector_regime.json.
    """
    publish_event("Macro Sector Scores", "running")

    if not _POLICY_PATH.exists():
        log.error("Macro policy config file not found at %s", _POLICY_PATH)
        publish_event(
            "Macro Sector Scores", "error", message="macro_policy.json not found"
        )
        return {}

    try:
        with open(_POLICY_PATH, "r", encoding="utf-8") as f:
            policy = json.load(f)
    except Exception as exc:
        log.error("Failed to read macro policy config: %s", exc)
        publish_event("Macro Sector Scores", "error", message=str(exc))
        return {}

    rbi_stance = policy.get("rbi_stance", "neutral").lower()
    capex_sectors = set(policy.get("capex_sectors", []))
    pli_sectors = set(policy.get("pli_sectors", []))
    last_updated_str = policy.get("last_updated", "")

    # Stance points
    if rbi_stance == "accommodative":
        rbi_pts = 4
    elif rbi_stance == "neutral":
        rbi_pts = 2
    else:
        rbi_pts = 0

    # Parse last updated date for staleness check
    is_stale = False
    try:
        last_updated = datetime.strptime(last_updated_str, "%Y-%m-%d").date()
        if date.today() - last_updated > timedelta(days=90):
            is_stale = True
            log.warning(
                "Macro policy config is stale (> 90 days since last update: %s)",
                last_updated_str,
            )
    except Exception as exc:
        log.warning("Failed to parse last_updated date '%s': %s", last_updated_str, exc)
        is_stale = True

    sectors_scores = {}

    for sector, ticker in SECTOR_TO_MACRO.items():
        # Capex points
        budget_pts = 3 if sector in capex_sectors else 0

        # PLI points
        pli_pts = 2 if sector in pli_sectors else 0

        # Momentum points
        mom_pts, z_score = _compute_momentum_pts(ticker)

        total_score = rbi_pts + budget_pts + pli_pts + mom_pts

        # Determine label
        if total_score >= 7:
            label = "POSITIVE"
        elif total_score >= 5:
            label = "NEUTRAL"
        else:
            label = "NEGATIVE"

        sectors_scores[sector] = {
            "score": total_score,
            "label": label,
            "rbi_pts": rbi_pts,
            "budget_pts": budget_pts,
            "pli_pts": pli_pts,
            "momentum_pts": mom_pts,
            "momentum_z": round(z_score, 4),
        }

    output_data = {
        "last_updated": last_updated_str,
        "is_stale": is_stale,
        "sectors": sectors_scores,
    }

    _REGIME_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(_REGIME_PATH, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2)
        log.info("Saved sector scores to %s", _REGIME_PATH)
    except Exception as exc:
        log.error("Failed to save sector regime json: %s", exc)
        publish_event("Macro Sector Scores", "error", message=str(exc))
        return output_data

    stale_note = " [STALE]" if is_stale else ""
    publish_event(
        "Macro Sector Scores",
        "done",
        rows_processed=len(sectors_scores),
        message=f"{len(sectors_scores)} sectors scored{stale_note}",
    )
    return output_data


def load_sector_regime() -> dict | None:
    """Loads current sector regime scores from signals JSON."""
    if not _REGIME_PATH.exists():
        log.info("Sector regime signals not found, running computation first")
        return compute_sector_scores()

    try:
        with open(_REGIME_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        log.error("Failed to load sector regime: %s", exc)
        return None
