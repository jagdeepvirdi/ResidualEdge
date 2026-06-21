"""
Strategy A engine: ties orthogonalization → z-score signals → beta gating
into a single call that returns a dashboard-ready snapshot.

SAFETY: No live order routing.  No network calls to any broker endpoint.
Output is read-only state for the SSE dashboard and logging only.
"""
import logging
from dataclasses import dataclass

import config
from strategy_a.orthogonalization import compute_residuals
from strategy_a.portfolio import compute_portfolio_beta, select_pairs_within_beta_limit
from strategy_a.signals import (
    PairSignal,
    build_scatter_z,
    compute_z_scores,
    generate_pairs,
)

log = logging.getLogger(__name__)


@dataclass
class StrategyASnapshot:
    scatter_z: list[float]    # z-scores for all symbols (scatter chart)
    pairs: list[PairSignal]   # beta-gated long/short pair signals
    portfolio_beta: float     # net portfolio market beta
    n_outliers: int           # symbols with |z| > threshold
    n_symbols: int            # total symbols processed


def run_strategy_a() -> StrategyASnapshot:
    """
    Full Strategy A cycle.  Safe to call at any time; never touches a
    live broker endpoint.
    """
    log.info("Strategy A: starting (window=%dd)", config.STRATEGY_A_WINDOW_DAYS)

    results = compute_residuals()
    if not results:
        log.warning("Strategy A: no residual data — returning empty snapshot")
        return StrategyASnapshot(
            scatter_z=[], pairs=[], portfolio_beta=0.0, n_outliers=0, n_symbols=0
        )

    states = compute_z_scores(results)
    
    # Save latest z-scores for conviction engine
    import json
    from pathlib import Path
    a_signals_path = Path("data/signals/strategy_a_latest.json")
    a_signals_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(a_signals_path, "w", encoding="utf-8") as f:
            json.dump({s.symbol: {"z_score": s.z_score, "beta": s.beta_market} for s in states}, f, indent=2)
        log.info("Saved Strategy A latest signals to %s", a_signals_path)
    except Exception as exc:
        log.error("Failed to save Strategy A signals: %s", exc)

    scatter = build_scatter_z(states)
    n_outliers = sum(1 for z in scatter if abs(z) > config.STRATEGY_A_Z_THRESHOLD)

    log.info("Strategy A: %d symbols → %d z-scores, %d outliers (|z|>%.1f)",
             len(results), len(states), n_outliers, config.STRATEGY_A_Z_THRESHOLD)

    raw_pairs = generate_pairs(states)
    states_by_symbol = {s.symbol: s for s in states}
    approved_pairs = select_pairs_within_beta_limit(raw_pairs, states_by_symbol)
    portfolio_beta = compute_portfolio_beta(approved_pairs)

    log.info("Strategy A: %d raw pairs → %d approved | portfolio β=%+.4f | limit ±%.2f",
             len(raw_pairs), len(approved_pairs), portfolio_beta, config.STRATEGY_A_BETA_LIMIT)

    return StrategyASnapshot(
        scatter_z=scatter,
        pairs=approved_pairs,
        portfolio_beta=portfolio_beta,
        n_outliers=n_outliers,
        n_symbols=len(states),
    )
