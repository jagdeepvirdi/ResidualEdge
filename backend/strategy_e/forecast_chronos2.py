"""
Priority 11 — Chronos-2 spread uncertainty quantifier.

Tries to import chronos-forecasting (Amazon, pip install chronos-forecasting).
Falls back to a bootstrapped quantile estimator if not available.

Interface used by fm_backtest_gate.py:
    predict_size_multiplier(spread_history) -> float
        1.0   Narrow uncertainty band → full position size
        0.75  Moderate uncertainty  → 75% position
        0.5   Wide uncertainty band → 50% position

Installation (optional):
    pip install chronos-forecasting    # installs torch backend automatically
    # Model is pulled from HuggingFace on first use (~1 GB download)
    #   amazon/chronos-t5-small  (fastest, less accurate)
    #   amazon/chronos-t5-large  (more accurate, ~2 GB)
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

log = logging.getLogger(__name__)

_CHRONOS_AVAILABLE = False
_chronos_pipeline = None

try:
    from chronos import BaseChronosPipeline  # type: ignore

    _CHRONOS_AVAILABLE = True
    log.info("Chronos-2 available — using real model for V3 uncertainty bands.")
except ImportError:
    log.info(
        "Chronos not installed — V3 will use bootstrap quantile proxy. pip install chronos-forecasting"
    )


def _bootstrap_uncertainty(
    spread: np.ndarray,
    steps: int = 5,
    n_samples: int = 500,
    seed: int = 42,
) -> tuple[float, float]:
    """
    Bootstrap percentile bands — proxy for Chronos-2 when package is absent.

    Samples `n_samples` random walk paths from the empirical return distribution
    of the last 30 days, then returns (P10, P90) of the `steps`-step-ahead spread.
    """
    rng = np.random.default_rng(seed)
    window = min(30, len(spread) - 1)
    returns = np.diff(spread[-window - 1 :])  # daily changes
    if len(returns) == 0:
        return float(spread[-1]), float(spread[-1])

    # Monte Carlo forward paths
    idxs = rng.integers(0, len(returns), size=(n_samples, steps))
    paths = returns[idxs].cumsum(axis=1)
    final_values = spread[-1] + paths[:, -1]
    p10 = float(np.percentile(final_values, 10))
    p90 = float(np.percentile(final_values, 90))
    return p10, p90


def _load_chronos_pipeline() -> Optional[object]:
    """Lazily load the Chronos pipeline (downloaded on first call)."""
    global _chronos_pipeline
    if _chronos_pipeline is not None:
        return _chronos_pipeline
    try:
        pipeline = BaseChronosPipeline.from_pretrained(
            "amazon/chronos-t5-small",  # 250 MB; upgrade to -large for production
            device_map="cpu",
            torch_dtype="bfloat16",
        )
        _chronos_pipeline = pipeline
        log.info("Chronos-2 pipeline loaded (chronos-t5-small).")
        return _chronos_pipeline
    except Exception as exc:
        log.error("Chronos pipeline load failed: %s — using bootstrap proxy.", exc)
        return None


def predict_size_multiplier(
    spread_history: np.ndarray,
    steps_ahead: int = 5,
    n_quantile_samples: int = 20,
) -> float:
    """
    Return position-size multiplier based on forecast uncertainty.

    A wide percentile band (spread uncertainty high) → reduce size to limit
    exposure when mean-reversion timing is uncertain.

    Logic:
        relative_width = (P90 - P10) / spread_std_60d
        relative_width < 1.2   → 1.0  (narrow, high conviction)
        1.2 ≤ width < 2.0      → 0.75 (moderate)
        width ≥ 2.0            → 0.5  (wide, low conviction)

    Args:
        spread_history:      spread values (most recent last).
        steps_ahead:         forecast horizon in days.
        n_quantile_samples:  number of Chronos sample paths (only used if real model).
    """
    if len(spread_history) < 20:
        return 1.0

    window = min(60, len(spread_history))
    spread_std = float(spread_history[-window:].std())
    if spread_std < 1e-9:
        return 1.0

    if _CHRONOS_AVAILABLE:
        pipeline = _load_chronos_pipeline()
        if pipeline is not None:
            try:
                import torch  # type: ignore

                context = torch.tensor(
                    spread_history[-512:], dtype=torch.float32
                ).unsqueeze(0)
                quantiles, mean = pipeline.predict_quantiles(
                    context=context,
                    prediction_length=steps_ahead,
                    quantile_levels=[0.1, 0.9],
                    num_samples=n_quantile_samples,
                )
                # quantiles shape: (batch=1, prediction_length, 2)
                p10 = float(quantiles[0, -1, 0])
                p90 = float(quantiles[0, -1, 1])
                relative_width = (p90 - p10) / spread_std
                return _width_to_multiplier(relative_width)
            except Exception as exc:
                log.debug("Chronos inference failed, using bootstrap: %s", exc)

    # Bootstrap proxy
    p10, p90 = _bootstrap_uncertainty(spread_history, steps=steps_ahead)
    relative_width = (p90 - p10) / spread_std
    return _width_to_multiplier(relative_width)


def _width_to_multiplier(relative_width: float) -> float:
    if relative_width < 1.2:
        return 1.0
    if relative_width < 2.0:
        return 0.75
    return 0.5


def is_using_real_model() -> bool:
    """True if the actual Chronos package is available."""
    return _CHRONOS_AVAILABLE
