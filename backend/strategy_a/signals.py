"""
Signal generation: rolling z-score outlier detection and long/short pair selection.

A symbol's residual z-score is computed against a rolling window of its own
idiosyncratic return history.  Outliers (|z| > Z_THRESHOLD) are mean-reversion
candidates.  Pairs are formed within each sector: most-negative z → long leg,
most-positive z → short leg.
"""
import logging
from dataclasses import dataclass

import numpy as np

import config
from strategy_a.orthogonalization import ResidualResult

log = logging.getLogger(__name__)

Z_WINDOW = 63       # rolling window (trading days) for z-score computation
MAX_PAIRS = 10      # cap on returned pairs per snapshot


@dataclass
class SignalState:
    symbol: str
    sector: str | None
    z_score: float        # latest rolling z-score of idiosyncratic residual
    beta_market: float    # asset's sensitivity to Nifty 50


@dataclass
class PairSignal:
    long_symbol: str      # negative z (residual below mean → expect reversion up)
    short_symbol: str     # positive z (residual above mean → expect reversion down)
    z_score: float        # half the spread z-distance (signal strength proxy)
    pair_beta: float      # net market beta of the pair (long β − short β)
    pnl: float            # paper P&L ₹; 0.0 until positions are tracked (Phase 4)


def compute_z_scores(results: list[ResidualResult]) -> list[SignalState]:
    """
    Compute rolling Z_WINDOW z-score of each symbol's idiosyncratic residual.
    Returns a SignalState for every symbol with enough history.
    """
    states: list[SignalState] = []

    for r in results:
        series = r.residuals.dropna()
        if len(series) < Z_WINDOW:
            continue

        rolling_mu = series.rolling(Z_WINDOW).mean()
        rolling_sd = series.rolling(Z_WINDOW).std().replace(0, np.nan)
        z_series = (series - rolling_mu) / rolling_sd

        latest_z = float(z_series.iloc[-1])
        if np.isnan(latest_z):
            continue

        states.append(SignalState(
            symbol=r.symbol,
            sector=r.sector,
            z_score=latest_z,
            beta_market=r.beta_market,
        ))

    log.debug("compute_z_scores: %d states computed", len(states))
    return states


def generate_pairs(states: list[SignalState]) -> list[PairSignal]:
    """
    Within each sector, form long/short pairs from the most extreme outliers:
      - long  = symbol with z_score < −Z_THRESHOLD (undervalued, expect to rise)
      - short = symbol with z_score > +Z_THRESHOLD (overvalued, expect to fall)

    Pairs are ranked by signal strength (|spread z|) and capped at MAX_PAIRS.
    """
    threshold = config.STRATEGY_A_Z_THRESHOLD

    by_sector: dict[str, list[SignalState]] = {}
    for s in states:
        key = s.sector or "_no_sector"
        by_sector.setdefault(key, []).append(s)

    pairs: list[PairSignal] = []

    for _, members in by_sector.items():
        longs  = sorted([m for m in members if m.z_score < -threshold], key=lambda x: x.z_score)
        shorts = sorted([m for m in members if m.z_score >  threshold], key=lambda x: x.z_score, reverse=True)

        if not longs or not shorts:
            continue

        long_sym  = longs[0]   # most negative z → strongest long signal
        short_sym = shorts[0]  # most positive z → strongest short signal

        pair_beta = long_sym.beta_market - short_sym.beta_market
        # z_score for the pair = half the absolute spread (both legs are outliers)
        spread_z = abs(long_sym.z_score - short_sym.z_score) / 2.0

        pairs.append(PairSignal(
            long_symbol=long_sym.symbol,
            short_symbol=short_sym.symbol,
            z_score=round(spread_z, 3),
            pair_beta=round(pair_beta, 4),
            pnl=0.0,
        ))

    pairs.sort(key=lambda p: p.z_score, reverse=True)
    log.info("generate_pairs: %d sector pairs generated (%d capped at %d)",
             len(pairs), min(len(pairs), MAX_PAIRS), MAX_PAIRS)
    return pairs[:MAX_PAIRS]


def build_scatter_z(states: list[SignalState]) -> list[float]:
    """Return the full list of z-scores for the scatter chart (one point per symbol)."""
    return [s.z_score for s in states]
