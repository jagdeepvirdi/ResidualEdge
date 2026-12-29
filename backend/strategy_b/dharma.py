"""
Dharma Legend Convergence Layer — Strategy B Signal Enhancement (Priority 4-A).

Computes a 0–1 Dharma score per symbol combining:

  Buffett sub-score  (weight 0.6):
    Quality proxy from six fundamental metrics (each scored 0–1, averaged):
      ROE, D/E ratio, trailing P/E, FCF yield, Promoter %, 5-yr EPS CAGR
    Source: `fundamentals` DB table (populated by Phase 1 ingestion).
    Missing values are skipped (score averaged over available metrics only).

  Legend holding sub-score  (weight 0.4):
    Five legendary NSE investors each contribute +0.2 if they currently hold
    the symbol: RJ, VK, DK, AK, RD.
    Source: data/config/legend_holdings.json — refresh quarterly after SEBI filings.

Final dharma_score = 0.6 × buffett_score + 0.4 × legend_score  ∈ [0, 1]
Returns 0.0 for any symbol with no fundamentals data and no legend coverage.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
from sqlalchemy import select

from db.connection import get_engine
from db.models import fundamentals as fundamentals_table

log = logging.getLogger(__name__)

_LEGEND_PATH = Path(__file__).parents[2] / "data" / "config" / "legend_holdings.json"

_BUFFETT_WEIGHT = 0.6
_LEGEND_WEIGHT = 0.4
_LEGEND_KEYS = ["RJ", "VK", "DK", "AK", "RD"]
_LEGEND_PER_HIT = 1.0 / len(_LEGEND_KEYS)  # = 0.2 per investor


# ---------------------------------------------------------------------------
# Legend holdings loader (cached in-process; reload when file changes)
# ---------------------------------------------------------------------------

_legend_cache: dict[str, set[str]] | None = None


def _load_legend() -> dict[str, set[str]]:
    """Return {investor_key: {symbol, ...}}. Cached for the process lifetime."""
    global _legend_cache
    if _legend_cache is not None:
        return _legend_cache

    if not _LEGEND_PATH.exists():
        log.warning(
            "legend_holdings.json not found at %s — legend sub-score will be 0.0",
            _LEGEND_PATH,
        )
        _legend_cache = {k: set() for k in _LEGEND_KEYS}
        return _legend_cache

    try:
        raw = json.loads(_LEGEND_PATH.read_text(encoding="utf-8"))
        _legend_cache = {k: set(raw.get(k, [])) for k in _LEGEND_KEYS}
        total = sum(len(v) for v in _legend_cache.values())
        log.info(
            "Legend holdings loaded: %d entries across %d investors",
            total,
            len(_LEGEND_KEYS),
        )
    except (json.JSONDecodeError, OSError) as exc:
        log.warning(
            "Could not parse legend_holdings.json (%s) — defaulting to empty", exc
        )
        _legend_cache = {k: set() for k in _LEGEND_KEYS}

    return _legend_cache


# ---------------------------------------------------------------------------
# Buffett scoring helpers  (each returns 0.0–1.0)
# ---------------------------------------------------------------------------


def _score_roe(roe: float | None) -> float | None:
    """Higher ROE = better. Anchor: 0% → 0.0; 10% → 0.5; ≥ 20% → 1.0."""
    if roe is None or np.isnan(roe):
        return None
    if roe <= 0.0:
        return 0.0
    if roe >= 0.20:
        return 1.0
    if roe <= 0.10:
        return roe / 0.10 * 0.5
    return 0.5 + (roe - 0.10) / 0.10 * 0.5


def _score_de(de: float | None) -> float | None:
    """Lower D/E = better. Anchor: 0 → 1.0; 1.0 → 0.5; ≥ 2.0 → 0.0."""
    if de is None or np.isnan(de):
        return None
    if de <= 0.0:
        return 1.0
    if de >= 2.0:
        return 0.0
    if de <= 0.5:
        return 1.0 - de / 0.5 * 0.25  # 1.0 → 0.75
    if de <= 1.0:
        return 0.75 - (de - 0.5) / 0.5 * 0.25  # 0.75 → 0.5
    return 0.5 - (de - 1.0) / 1.0 * 0.5  # 0.5 → 0.0


def _score_pe(pe: float | None) -> float | None:
    """Lower P/E = better. Anchor: ≤ 10 → 1.0; 25 → 0.5; ≥ 40 → 0.0. Negative → 0.0."""
    if pe is None or np.isnan(pe):
        return None
    if pe <= 0:
        return 0.0
    if pe <= 10:
        return 1.0
    if pe >= 40:
        return 0.0
    if pe <= 25:
        return 1.0 - (pe - 10) / 15 * 0.5  # 1.0 → 0.5
    return 0.5 - (pe - 25) / 15 * 0.5  # 0.5 → 0.0


def _score_fcf_yield(fcf: float | None) -> float | None:
    """Higher FCF yield = better. Anchor: ≤ 0 → 0.0; 3% → 0.5; ≥ 8% → 1.0."""
    if fcf is None or np.isnan(fcf):
        return None
    if fcf <= 0.0:
        return 0.0
    if fcf >= 0.08:
        return 1.0
    if fcf <= 0.03:
        return fcf / 0.03 * 0.5
    return 0.5 + (fcf - 0.03) / 0.05 * 0.5


def _score_promoter(pct: float | None) -> float | None:
    """Higher promoter holding = better. Anchor: ≤ 20% → 0.0; 40% → 0.5; ≥ 60% → 1.0."""
    if pct is None or np.isnan(pct):
        return None
    # pct stored as fraction (e.g. 0.60 = 60%) or as percent? Check fundamentals schema.
    # Schema: promoter_pct Numeric(8,4) — assuming stored as percent (e.g. 60.0 = 60%)
    # Normalise to fraction if needed.
    if pct > 1.5:  # stored as percent
        pct = pct / 100.0
    if pct <= 0.20:
        return 0.0
    if pct >= 0.60:
        return 1.0
    if pct <= 0.40:
        return (pct - 0.20) / 0.20 * 0.5
    return 0.5 + (pct - 0.40) / 0.20 * 0.5


def _score_eps_growth(growth: float | None) -> float | None:
    """Higher 5yr EPS CAGR = better. Anchor: ≤ 0 → 0.0; 10% → 0.5; ≥ 20% → 1.0."""
    if growth is None or np.isnan(growth):
        return None
    if growth <= 0.0:
        return 0.0
    if growth >= 0.20:
        return 1.0
    if growth <= 0.10:
        return growth / 0.10 * 0.5
    return 0.5 + (growth - 0.10) / 0.10 * 0.5


def _buffett_score(
    roe: float | None,
    de: float | None,
    pe: float | None,
    fcf: float | None,
    promoter: float | None,
    eps_growth: float | None,
) -> float:
    """
    Average all available component scores.  Returns 0.0 if no data at all.
    """
    raw = [
        _score_roe(roe),
        _score_de(de),
        _score_pe(pe),
        _score_fcf_yield(fcf),
        _score_promoter(promoter),
        _score_eps_growth(eps_growth),
    ]
    available = [s for s in raw if s is not None]
    return round(float(np.mean(available)), 4) if available else 0.0


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def compute_dharma_scores(symbols: list[str]) -> dict[str, float]:
    """
    Batch-compute Dharma scores for all requested symbols.

    Returns {symbol: dharma_score} (0.0–1.0).
    Symbols missing from the fundamentals table default to 0.0.
    """
    if not symbols:
        return {}

    # ----- Load latest fundamentals row per symbol -------------------------
    try:
        with get_engine().connect() as conn:
            rows = conn.execute(
                select(
                    fundamentals_table.c.symbol,
                    fundamentals_table.c.roe,
                    fundamentals_table.c.de_ratio,
                    fundamentals_table.c.pe_ratio,
                    fundamentals_table.c.fcf_yield,
                    fundamentals_table.c.promoter_pct,
                    fundamentals_table.c.eps_growth_5y,
                    fundamentals_table.c.trade_date,
                )
                .where(fundamentals_table.c.symbol.in_(symbols))
                .order_by(fundamentals_table.c.trade_date.desc())
            ).fetchall()
    except Exception as exc:
        log.warning(
            "Dharma: fundamentals DB query failed (%s) — all scores default to 0.0", exc
        )
        return {}

    # Keep only the latest row per symbol
    seen: set[str] = set()
    fund_map: dict[str, dict] = {}
    for r in rows:
        if r.symbol not in seen:
            seen.add(r.symbol)
            fund_map[r.symbol] = {
                "roe": float(r.roe) if r.roe is not None else None,
                "de_ratio": float(r.de_ratio) if r.de_ratio is not None else None,
                "pe_ratio": float(r.pe_ratio) if r.pe_ratio is not None else None,
                "fcf_yield": float(r.fcf_yield) if r.fcf_yield is not None else None,
                "promoter_pct": float(r.promoter_pct)
                if r.promoter_pct is not None
                else None,
                "eps_growth_5y": float(r.eps_growth_5y)
                if r.eps_growth_5y is not None
                else None,
            }

    # ----- Load legend holdings --------------------------------------------
    legend = _load_legend()

    # ----- Compute per-symbol score ----------------------------------------
    result: dict[str, float] = {}

    for sym in symbols:
        # Buffett sub-score
        fd = fund_map.get(sym, {})
        b_score = _buffett_score(
            roe=fd.get("roe"),
            de=fd.get("de_ratio"),
            pe=fd.get("pe_ratio"),
            fcf=fd.get("fcf_yield"),
            promoter=fd.get("promoter_pct"),
            eps_growth=fd.get("eps_growth_5y"),
        )

        # Legend holding sub-score
        l_score = sum(_LEGEND_PER_HIT for inv in _LEGEND_KEYS if sym in legend[inv])

        dharma = round(_BUFFETT_WEIGHT * b_score + _LEGEND_WEIGHT * l_score, 4)
        result[sym] = dharma

    covered = sum(1 for sym in symbols if sym in fund_map)
    log.info(
        "Dharma scores computed: %d/%d symbols had fundamentals data",
        covered,
        len(symbols),
    )
    return result
