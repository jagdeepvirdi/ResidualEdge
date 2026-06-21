"""
Priority 11 — TimesFM spread direction forecaster.

Tries to import timesfm (Google Research, pip install timesfm[torch]).
Falls back to AR(5) autoregression if not available.

Interface used by fm_backtest_gate.py:
    predict_direction(spread_history, steps_ahead=5) -> float
        +1.0  FM predicts spread will move toward mean  (confirms z-score signal)
         0.0  FM is neutral
        -1.0  FM predicts spread will move away from mean (opposes z-score signal)

Installation (optional — required for non-proxy results):
    pip install timesfm[torch]          # PyTorch backend
    or
    pip install timesfm[jax]            # JAX backend (faster on GPU)
"""

from __future__ import annotations

import logging
import warnings

import numpy as np

log = logging.getLogger(__name__)

_TIMESFM_AVAILABLE = False
_timesfm_model = None

try:
    import timesfm  # type: ignore

    _TIMESFM_AVAILABLE = True
    log.info("TimesFM available — using real model for V1 direction vote.")
except ImportError:
    log.info(
        "TimesFM not installed — V1 will use AR(5) proxy. pip install timesfm[torch]"
    )


def _ar5_forecast(spread: np.ndarray, steps: int = 5) -> np.ndarray:
    """
    AR(5) autoregressive forecast — proxy for TimesFM when package is absent.

    Fits a 5-lag AR model on spread levels via OLS and projects `steps` ahead
    using recursive 1-step prediction.  No look-ahead: only uses history up to
    the current point.
    """
    n = len(spread)
    lags = 5
    if n < lags + steps + 5:
        return np.full(steps, spread[-1])

    # Build design matrix: Y = X @ [phi_1, ..., phi_5, intercept]
    Y = spread[lags:]
    X = np.column_stack(
        [spread[lags - i - 1 : n - i - 1] for i in range(lags)] + [np.ones(n - lags)]
    )
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            coeffs = np.linalg.lstsq(X, Y, rcond=None)[0]
    except np.linalg.LinAlgError:
        return np.full(steps, spread[-1])

    # Recursive forecast
    buf = list(spread[-lags:])
    forecasts = []
    intercept = float(coeffs[-1])
    phi = coeffs[:-1]
    for _ in range(steps):
        nxt = float(np.dot(phi, list(reversed(buf[-lags:]))) + intercept)
        forecasts.append(nxt)
        buf.append(nxt)

    return np.array(forecasts)


def _load_timesfm_model():
    """Lazily load the TimesFM model (large — only load once)."""
    global _timesfm_model
    if _timesfm_model is not None:
        return _timesfm_model
    try:
        tfm = timesfm.TimesFm(
            hparams=timesfm.TimesFmHparams(
                backend="torch",
                per_core_batch_size=32,
                horizon_len=10,
            ),
            checkpoint=timesfm.TimesFmCheckpoint(
                huggingface_repo_id="google/timesfm-1.0-200m-pytorch"
            ),
        )
        _timesfm_model = tfm
        log.info("TimesFM model loaded.")
        return _timesfm_model
    except Exception as exc:
        log.error("TimesFM model load failed: %s — falling back to AR proxy.", exc)
        return None


def predict_direction(
    spread_history: np.ndarray,
    current_z: float,
    steps_ahead: int = 5,
) -> float:
    """
    Forecast whether the spread will move toward or away from its mean.

    Returns:
        +1.0  FM confirms the z-score signal (spread will revert)
         0.0  FM is neutral or cannot forecast
        -1.0  FM opposes the z-score signal (spread may diverge)

    Args:
        spread_history: array of spread values (most recent last).
        current_z:      current z-score (used to determine expected mean-reversion direction).
        steps_ahead:    horizon for the forecast.
    """
    if len(spread_history) < 20:
        return 0.0

    # Expected direction of spread for mean-reversion to work
    expected_direction = -np.sign(current_z) if abs(current_z) > 0.1 else 0.0

    if _TIMESFM_AVAILABLE:
        model = _load_timesfm_model()
        if model is not None:
            try:
                # TimesFM expects shape (batch, context_len) and freq token
                ctx = (
                    spread_history[-512:]
                    if len(spread_history) >= 512
                    else spread_history
                )
                forecasts, _ = model.forecast(
                    inputs=[ctx.tolist()],
                    freq=[0],  # 0 = daily
                )
                fc = np.array(forecasts[0])[:steps_ahead]
                current = float(spread_history[-1])
                avg_fc = float(fc.mean())
                fm_direction = np.sign(avg_fc - current)
                return (
                    float(np.sign(fm_direction * expected_direction))
                    if expected_direction != 0
                    else 0.0
                )
            except Exception as exc:
                log.debug("TimesFM inference failed, using AR proxy: %s", exc)

    # AR(5) proxy
    fc = _ar5_forecast(spread_history, steps=steps_ahead)
    current = float(spread_history[-1])
    avg_fc = float(fc.mean())
    fm_direction = np.sign(avg_fc - current)
    if expected_direction == 0.0:
        return 0.0
    return float(np.sign(fm_direction * expected_direction))


def is_using_real_model() -> bool:
    """True if the actual TimesFM package is available (even if model not loaded yet)."""
    return _TIMESFM_AVAILABLE
