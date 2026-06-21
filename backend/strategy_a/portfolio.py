"""
Paper portfolio beta management for Strategy A.

Greedily selects pairs from strongest signal to weakest, dropping any pair
that would push the portfolio's net market beta outside the ±BETA_LIMIT band.

SAFETY: this module contains zero broker API calls.  All state is in-memory.
The safety constraint is enforced here in code, not just by convention.
"""
import logging

import config
from strategy_a.signals import PairSignal, SignalState

log = logging.getLogger(__name__)


def compute_portfolio_beta(approved_pairs: list[PairSignal]) -> float:
    """
    Equal-weight net beta across approved pairs.
    Each pair contributes (long β − short β) / n_pairs to portfolio beta.
    """
    if not approved_pairs:
        return 0.0
    return round(sum(p.pair_beta for p in approved_pairs) / len(approved_pairs), 4)


def select_pairs_within_beta_limit(
    pairs: list[PairSignal],
    states_by_symbol: dict[str, SignalState],
) -> list[PairSignal]:
    """
    Greedy beta-gating: add pairs in signal-strength order, skip any that
    would breach ±BETA_LIMIT when added to the running equal-weight portfolio.

    Returns the approved subset (may be empty if all pairs breach the limit).
    """
    limit = config.STRATEGY_A_BETA_LIMIT
    approved: list[PairSignal] = []
    running_beta = 0.0

    for pair in pairs:
        candidate_count = len(approved) + 1
        # Recompute the equal-weight beta if this pair is added
        candidate_beta = (running_beta * len(approved) + pair.pair_beta) / candidate_count

        if abs(candidate_beta) <= limit:
            approved.append(pair)
            running_beta = candidate_beta
            log.debug("Pair %s/%s approved | portfolio β=%.4f", pair.long_symbol, pair.short_symbol, running_beta)
        else:
            log.debug("Pair %s/%s skipped: β would be %.4f (limit ±%.2f)",
                      pair.long_symbol, pair.short_symbol, candidate_beta, limit)

    return approved
