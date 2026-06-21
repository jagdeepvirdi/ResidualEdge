"""
Priority 11 — Kronos volatility-regime forecaster.

Tries to import Kronos (shiyu-coder/Kronos — not on PyPI; requires git clone).
Falls back to EWMA vol regime filter if not available.

Interface used by fm_backtest_gate.py:
    predict_vol_regime(price_history_a, price_history_b, hedge_ratio) -> float
        1.0  Normal volatility  → full position size
        0.5  High-vol regime   → half position (reduce exposure during turbulence)

Kronos installation (optional, non-trivial):
    git clone https://github.com/shiyu-coder/Kronos
    cd Kronos
    pip install -r requirements.txt
    pip install -e .
    # Then ensure PYTHONPATH includes the Kronos directory

    Kronos takes OHLCV K-line sequences and forecasts next-day close + predicted range.
    High predicted range relative to historical = HIGH vol regime.
"""

from __future__ import annotations

import logging

import numpy as np

log = logging.getLogger(__name__)

_KRONOS_AVAILABLE = False
_kronos_model = None

try:
    from kronos.model import KronosForecaster  # type: ignore

    _KRONOS_AVAILABLE = True
    log.info("Kronos available — using real model for V2 vol regime.")
except ImportError:
    log.info(
        "Kronos not installed — V2 will use EWMA vol proxy. See forecast_kronos.py for install instructions."
    )


def _ewma_vol_regime(
    log_returns: np.ndarray,
    short_span: int = 10,
    long_span: int = 60,
    regime_threshold: float = 1.5,
) -> float:
    """
    EWMA volatility regime — proxy for Kronos when package is absent.

    Compares short-term EWMA variance to long-term EWMA variance.
    If short > threshold × long → HIGH volatility regime → return 0.5.
    """
    if len(log_returns) < long_span:
        return 1.0

    def ewma(arr: np.ndarray, span: int) -> float:
        alpha = 2.0 / (span + 1.0)
        v = float(arr[0] ** 2)
        for r in arr[1:]:
            v = alpha * float(r) ** 2 + (1 - alpha) * v
        return v

    short_var = ewma(log_returns[-short_span:], short_span)
    long_var = ewma(log_returns[-long_span:], long_span)
    if long_var < 1e-12:
        return 1.0
    return 0.5 if (short_var / long_var) > regime_threshold**2 else 1.0


def _kronos_vol_regime(
    prices_a: np.ndarray,
    prices_b: np.ndarray,
    hedge_ratio: float,
) -> float:
    """
    Use Kronos to forecast next-day range for each leg and derive vol regime.
    """
    try:
        model = _load_kronos_model()
        if model is None:
            raise RuntimeError("Kronos model unavailable")

        # Build OHLCV from daily close sequences (synthetic OHLC from close only)
        def _close_to_klines(closes: np.ndarray, window: int = 64) -> np.ndarray:
            """Approximate OHLCV from close prices (O=prev_close, H=max, L=min, V=1)."""
            c = closes[-window:]
            o = np.roll(c, 1)
            o[0] = c[0]
            h = np.maximum(o, c)
            lo = np.minimum(o, c)
            v = np.ones_like(c)
            return np.stack([o, h, lo, c, v], axis=-1)  # (window, 5)

        klines_a = _close_to_klines(prices_a)
        klines_b = _close_to_klines(prices_b)

        # Forecast next-day range (H - L) for each leg
        pred_a = model.predict(klines_a)
        pred_b = model.predict(klines_b)
        predicted_range_a = float(pred_a["high"]) - float(pred_a["low"])
        predicted_range_b = float(pred_b["high"]) - float(pred_b["low"])

        # Spread vol from Kronos predictions
        spread_vol_today = abs(predicted_range_a - hedge_ratio * predicted_range_b)

        # Historical spread daily range (approximate)
        spread = prices_a[-60:] - hedge_ratio * prices_b[-60:]
        hist_daily_range = np.abs(np.diff(spread)).mean() if len(spread) > 1 else 1.0

        ratio = spread_vol_today / (hist_daily_range + 1e-9)
        return 0.5 if ratio > 1.5 else 1.0

    except Exception as exc:
        log.debug("Kronos inference failed, using EWMA proxy: %s", exc)
        # Fall through to EWMA proxy below
        return None  # type: ignore


def _load_kronos_model():
    """Lazily load the Kronos forecaster."""
    global _kronos_model
    if _kronos_model is not None:
        return _kronos_model
    try:
        _kronos_model = KronosForecaster()
        log.info("Kronos model loaded.")
        return _kronos_model
    except Exception as exc:
        log.error("Kronos model load failed: %s", exc)
        return None


def predict_vol_regime(
    prices_a: np.ndarray,
    prices_b: np.ndarray,
    hedge_ratio: float,
) -> float:
    """
    Return position-size multiplier based on volatility regime.

    Args:
        prices_a:     Close prices for symbol A (most recent last).
        prices_b:     Close prices for symbol B (most recent last).
        hedge_ratio:  Frozen pair hedge ratio from PairConfig.

    Returns:
        1.0  Normal vol → full position
        0.5  High-vol regime → half position
    """
    if len(prices_a) < 20 or len(prices_b) < 20:
        return 1.0

    if _KRONOS_AVAILABLE:
        result = _kronos_vol_regime(prices_a, prices_b, hedge_ratio)
        if result is not None:
            return result

    # EWMA proxy on spread log-returns
    min_len = min(len(prices_a), len(prices_b))
    spread = prices_a[-min_len:] - hedge_ratio * prices_b[-min_len:]
    log_returns = np.diff(np.log(np.abs(spread) + 1.0))
    return _ewma_vol_regime(log_returns)


def is_using_real_model() -> bool:
    """True if the actual Kronos package is available."""
    return _KRONOS_AVAILABLE
