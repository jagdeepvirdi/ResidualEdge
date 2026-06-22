"""
Rebalancer for Strategy B: select top-N holdings and compute score-proportional weights.

Weight computation:
  raw_weight_i = score_i / Σ score_j   (score-proportional)
  Each weight is then capped at STRATEGY_B_MAX_WEIGHT.
  After capping, residual weight is redistributed proportionally to uncapped holdings
  until convergence (iterative cap enforcement).

Priority 4-C: Kelly Criterion Position Sizer
  compute_kelly_weights() derives the Half-Kelly fraction from config (or live
  backtest stats when supplied).  The fraction is advisory metadata attached to
  each HoldingAllocation; the actual notional still deploys the full configured
  capital so that Strategy B remains a "saturated compounder."

SAFETY: this module allocates notional only — it never calls a broker endpoint.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import config
from strategy_b.scorer import ScoredStock

log = logging.getLogger(__name__)


@dataclass
class HoldingAllocation:
    symbol: str
    score: float  # normalised EN score 0 – 1
    weight: float  # portfolio weight 0 – 1 (sums to 1.0 across top-N)
    notional: float  # ₹ notional allocated
    current_price: float
    div_yield: float
    kelly_fraction: float = 0.0  # Half-Kelly advisory sizing fraction (Priority 4-C)


def _enforce_weight_caps(
    weights: list[float], caps: list[float], max_iters: int = 20
) -> list[float]:
    """
    Iteratively redistribute weight from capped positions to uncapped ones
    until all weights are within [0, cap_i] and sum ≈ 1.
    """
    w = [min(x, cap_i) for x, cap_i in zip(weights, caps)]
    for _ in range(max_iters):
        total = sum(w)
        if abs(total - 1.0) < 1e-9:
            break
        overflow = total - 1.0
        uncapped_idx = [i for i, wi in enumerate(w) if wi < caps[i] - 1e-9]
        if not uncapped_idx:
            break
        uncapped_total = sum(w[i] for i in uncapped_idx)
        if uncapped_total <= 0:
            break
        for i in uncapped_idx:
            w[i] -= overflow * (w[i] / uncapped_total)
            w[i] = max(0.0, min(w[i], caps[i]))
    # Final normalisation to absorb floating-point drift
    total = sum(w)
    if total > 0:
        w = [wi / total for wi in w]
    return w


def _get_symbols_sectors(symbols: list[str]) -> dict[str, str]:
    """Return {symbol: sector} from equities table."""
    try:
        from db.models import equities
        from db.connection import get_engine
        from sqlalchemy import select

        engine = get_engine()
        with engine.connect() as conn:
            rows = conn.execute(
                select(equities.c.symbol, equities.c.sector).where(
                    equities.c.symbol.in_(symbols)
                )
            ).fetchall()
        return {r.symbol: r.sector for r in rows if r.sector}
    except Exception as exc:
        log.warning("Failed to fetch sectors from DB: %s", exc)
        return {}


def compute_kelly_weights(
    scored: list[ScoredStock],
    backtest_stats: object | None = None,
) -> tuple[dict[str, float], dict[str, float]]:
    """
    Compute score-proportional weights (tilted by sector regimes, capped, summing to 1.0)
    and derive a per-stock Half-Kelly fraction from each stock's own return history.

    Args:
        scored:         Output of score_stocks().
        backtest_stats: Retained for API compatibility; no longer used for Kelly derivation
                        (per-stock historical data supersedes portfolio-level IR proxy).

    Returns:
        (weights_dict, kelly_dict)
        weights_dict: {symbol → weight} — capped score-proportional weights
        kelly_dict:   {symbol → half_kelly} — per-stock Half-Kelly advisory sizing fraction
    """
    from risk.gatekeeper import (
        kelly_fraction as _kelly_fraction,
        compute_per_stock_kelly_params,
    )

    if not scored:
        log.warning(
            "compute_kelly_weights: empty scored list — returning equal weights + 0 Kelly"
        )
        return {}, {}

    top_n = config.STRATEGY_B_TOP_N
    ranked = sorted(scored, key=lambda x: x.score, reverse=True)
    selected = [s for s in ranked if s.current_price > 0][:top_n]

    if not selected:
        return {}, {}

    total_score = sum(s.score for s in selected)
    if total_score <= 0:
        raw_weights = [1.0 / len(selected)] * len(selected)
    else:
        raw_weights = [s.score / total_score for s in selected]

    # Load sector regimes and apply cap tilts (±5%)
    from macro.sector_scores import load_sector_regime

    regime = load_sector_regime()
    sector_labels = {}
    if regime and "sectors" in regime:
        sector_labels = {
            sec: info.get("label", "NEUTRAL") for sec, info in regime["sectors"].items()
        }

    symbols = [s.symbol for s in selected]
    sectors_map = _get_symbols_sectors(symbols)

    caps = []
    for s in selected:
        lbl = sector_labels.get(sectors_map.get(s.symbol), "NEUTRAL")
        if lbl == "POSITIVE":
            cap_i = config.STRATEGY_B_MAX_WEIGHT + 0.05
        elif lbl == "NEGATIVE":
            cap_i = config.STRATEGY_B_MAX_WEIGHT - 0.05
        else:
            cap_i = config.STRATEGY_B_MAX_WEIGHT
        caps.append(cap_i)

    weights = _enforce_weight_caps(raw_weights, caps)
    weights_dict = {s.symbol: w for s, w in zip(selected, weights)}

    # Per-stock Half-Kelly derived from each stock's own historical return distribution
    kelly_dict: dict[str, float] = {}
    for s in selected:
        wr, avg_w, avg_l = compute_per_stock_kelly_params(s.symbol)
        kelly_dict[s.symbol] = _kelly_fraction(
            win_rate=wr,
            avg_win_pct=avg_w,
            avg_loss_pct=avg_l,
            half=True,
        )

    avg_kelly = sum(kelly_dict.values()) / len(kelly_dict) if kelly_dict else 0.0
    log.info(
        "Kelly sizing: per-stock Half-Kelly avg=%.4f (range %.4f–%.4f)",
        avg_kelly,
        min(kelly_dict.values()) if kelly_dict else 0.0,
        max(kelly_dict.values()) if kelly_dict else 0.0,
    )
    return weights_dict, kelly_dict


def rebalance(
    scored: list[ScoredStock], backtest_stats: object | None = None
) -> list[HoldingAllocation]:
    """
    Select top-N by EN score, compute Kelly-aware capped weights,
    return HoldingAllocation list (descending score order).

    Args:
        scored:         Scored stocks from score_stocks().
        backtest_stats: Optional BacktestStats passed through to compute_kelly_weights()
                        to derive a live Half-Kelly fraction.
    """
    capital = config.STRATEGY_B_CAPITAL

    if not scored:
        log.warning("Strategy B rebalancer: no valid holdings to allocate")
        return []

    weights_dict, kelly_dict = compute_kelly_weights(scored, backtest_stats)

    if not weights_dict:
        log.warning("Strategy B rebalancer: compute_kelly_weights returned empty dict")
        return []

    # Maintain descending score order for the dashboard
    ordered = sorted(
        weights_dict.keys(), key=lambda sym: weights_dict[sym], reverse=True
    )
    scored_map = {s.symbol: s for s in scored}

    allocations: list[HoldingAllocation] = []
    for sym in ordered:
        s = scored_map.get(sym)
        if s is None:
            continue
        w = weights_dict[sym]
        notional = capital * w
        allocations.append(
            HoldingAllocation(
                symbol=s.symbol,
                score=s.score,
                weight=round(w, 6),
                notional=round(notional, 2),
                current_price=s.current_price,
                div_yield=s.div_yield,
                kelly_fraction=kelly_dict.get(sym, 0.0),
            )
        )

    avg_kelly = sum(kelly_dict.get(h.symbol, 0.0) for h in allocations) / max(
        len(allocations), 1
    )
    log.info(
        "Strategy B rebalanced: %d holdings | capital=₹%.0f | max_wt=%.1f%% | avg ½-Kelly=%.4f",
        len(allocations),
        capital,
        config.STRATEGY_B_MAX_WEIGHT * 100,
        avg_kelly,
    )
    return allocations
