"""
Elastic-Net cross-sectional scorer for Strategy B.

Target (y):  div_consistency — fraction of the last 5 years with ≥1 dividend.
             This is the "longevity" signal we are trying to predict.

Features (X): div_yield, div_growth, log_mktcap, log_adtv, momentum_1y,
              volatility_252d.  All standardised before fitting.

The Elastic-Net formula (TASKS.md notation):

    β̂ = argmin_β { Σ (y - Xβ)² + λ [ α‖β‖² + (1-α)‖β‖₁ ] }

sklearn parameterisation:
    ElasticNet(alpha=λ, l1_ratio=(1-α))
    → l1_ratio=1.0 pure Lasso, l1_ratio=0.0 pure Ridge

After fitting, each stock's score = ŷ = β₀ + X @ β̂, then min-max normalised
to [0, 1] for the dashboard bar.  Stocks with no target value are excluded from
the training set but can still receive a predicted score.
"""
import logging
from dataclasses import dataclass

import numpy as np
from sklearn.linear_model import ElasticNet
from sklearn.preprocessing import StandardScaler

import config
from strategy_b.features import StockFeatures

log = logging.getLogger(__name__)

_FEATURE_NAMES = [
    "div_yield",
    "div_growth",
    "log_mktcap",
    "log_adtv",
    "momentum_1y",
    "volatility_252d",
    "dharma_score",   # Priority 4-A: Buffett quality + legend conviction (0–1)
    "fii_z_score",    # Priority 4-B: rolling 20d net FII buy z-score
]


@dataclass
class ScoredStock:
    symbol: str
    score: float            # normalised 0 – 1 (1 = highest quality)
    current_price: float
    div_yield: float
    div_consistency: float
    en_coefficients: dict[str, float]   # feature → coefficient (for logging/audit)


def _build_matrix(
    stocks: list[StockFeatures],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """
    Build (X, y, valid_mask, symbols_list).
    Rows with NaN in any feature or in y are excluded from training
    but kept in X for prediction after imputing with column medians.
    """
    n = len(stocks)
    X_raw = np.zeros((n, len(_FEATURE_NAMES)), dtype=float)
    y_raw = np.zeros(n, dtype=float)
    symbols = []

    for i, s in enumerate(stocks):
        X_raw[i] = [
            s.div_yield,
            s.div_growth,
            s.log_mktcap if s.log_mktcap is not None else np.nan,
            s.log_adtv   if s.log_adtv   is not None else np.nan,
            s.momentum_1y,
            s.volatility_252d,
            s.dharma_score,   # 0.0 when unavailable (neutral — no look-ahead)
            s.fii_z_score,    # 0.0 when unavailable (neutral)
        ]
        y_raw[i] = s.div_consistency
        symbols.append(s.symbol)

    # Impute missing feature values with column medians (median of non-NaN)
    X = X_raw.copy()
    for j in range(X.shape[1]):
        col = X[:, j]
        finite = col[np.isfinite(col)]
        if len(finite) > 0:
            col[~np.isfinite(col)] = float(np.median(finite))
        else:
            col[:] = 0.0
        X[:, j] = col

    # Training mask: rows where y is valid (div_consistency computed from ≥1 dividend)
    train_mask = np.isfinite(y_raw)

    return X, y_raw, train_mask, symbols


def score_stocks(stocks: list[StockFeatures]) -> list[ScoredStock]:
    """
    Fit Elastic-Net on the training subset, predict scores for all stocks,
    normalise to [0, 1].  Returns ScoredStock list (same order as input).
    """
    if len(stocks) < 5:
        log.warning("Strategy B: too few stocks (%d) to fit Elastic-Net", len(stocks))
        # Return minimal scores (equal weight fallback)
        return [
            ScoredStock(
                symbol=s.symbol,
                score=0.5,
                current_price=s.current_price,
                div_yield=s.div_yield,
                div_consistency=s.div_consistency,
                en_coefficients={},
            )
            for s in stocks
        ]

    X, y, train_mask, symbols = _build_matrix(stocks)

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    X_train = X_scaled[train_mask]
    y_train = y[train_mask]

    coefficients: dict[str, float] = {}

    if len(X_train) < 5:
        log.warning("Strategy B: only %d training samples — Elastic-Net skipped, using raw consistency", len(X_train))
        raw_scores = y.copy()
    else:
        model = ElasticNet(
            alpha=config.STRATEGY_B_EN_ALPHA,
            l1_ratio=config.STRATEGY_B_EN_L1_RATIO,
            max_iter=5000,
            fit_intercept=True,
            random_state=42,
        )
        model.fit(X_train, y_train)
        raw_scores = model.predict(X_scaled)
        coefficients = {name: float(coef) for name, coef in zip(_FEATURE_NAMES, model.coef_)}
        log.info("Strategy B EN coefficients: %s", coefficients)

    # Min-max normalise to [0, 1]
    lo, hi = float(raw_scores.min()), float(raw_scores.max())
    span = hi - lo if hi > lo else 1.0
    norm_scores = (raw_scores - lo) / span

    result: list[ScoredStock] = []
    for i, s in enumerate(stocks):
        result.append(ScoredStock(
            symbol=s.symbol,
            score=round(float(norm_scores[i]), 4),
            current_price=s.current_price,
            div_yield=s.div_yield,
            div_consistency=s.div_consistency,
            en_coefficients=coefficients,
        ))

    return result
