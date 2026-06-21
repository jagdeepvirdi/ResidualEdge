"""
Priority 11 — Daily FM forecast generator.

Runs after the morning data-ingestion cron.  For each deployed Strategy E pair:
  1. Loads recent price/spread history from DB
  2. Computes TimesFM direction vote, Kronos vol regime, Chronos uncertainty mult
  3. Projects 5-day z-score forecast (converted from spread forecast via current μ/σ)
  4. Writes research/fm_forecasts.json for the frontend

Prerequisite: fm_backtest_gate.py must have been run and written
              research/fm_gate_results.csv with PASS.

Usage:
    cd backend
    python -m strategy_e.fm_daily_forecasts
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

import numpy as np

from strategy_e.cointegration import load_pairs_from_config, _load_price_series
from strategy_e.forecast_timesfm import predict_direction as tfm_direction
from strategy_e.forecast_chronos2 import predict_size_multiplier as chronos_size
from strategy_e.forecast_kronos import predict_vol_regime as kronos_regime
from strategy_e.forecast_timesfm import _ar5_forecast
from strategy_e.forecast_chronos2 import _bootstrap_uncertainty

log = logging.getLogger(__name__)

_OUTPUT_PATH = Path(__file__).parents[2] / "research" / "fm_forecasts.json"
_GATE_CSV = Path(__file__).parents[2] / "research" / "fm_gate_results.csv"
_LOOKBACK = 400  # calendar days for price history
_Z_WINDOW = 60  # rolling z-score window
_FC_HORIZON = 5  # days to forecast


def _gate_passed() -> bool:
    """Read gate result from CSV. Returns False if file absent."""
    if not _GATE_CSV.exists():
        log.warning("Gate CSV not found (%s) — treating gate as FAIL.", _GATE_CSV)
        return False
    try:
        with open(_GATE_CSV, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("gate_result,"):
                    return line.split(",", 1)[1].strip() == "PASS"
    except Exception as exc:
        log.error("Failed to read gate CSV: %s", exc)
    return False


def _spread_to_z(spread_val: float, spread_mean: float, spread_std: float) -> float:
    if spread_std < 1e-9:
        return 0.0
    return round((spread_val - spread_mean) / spread_std, 4)


def _forecast_pair(
    pair_id: str,
    prices_a: np.ndarray,
    prices_b: np.ndarray,
    hedge_ratio: float,
) -> dict:
    """Generate FM forecasts for a single pair. Returns overlay dict."""
    n = min(len(prices_a), len(prices_b))
    prices_a = prices_a[-n:]
    prices_b = prices_b[-n:]
    spread = prices_a - hedge_ratio * prices_b

    # Current rolling z-score
    window = min(_Z_WINDOW, n - 1)
    seg = spread[-window - 1 : -1]
    spread_mean = float(seg.mean()) if len(seg) > 0 else 0.0
    spread_std = float(seg.std()) if len(seg) > 0 else 1.0
    current_z = _spread_to_z(float(spread[-1]), spread_mean, spread_std)

    # ── TimesFM / AR proxy — 5-day spread forecast → z-score series ──────────
    spread_fc = _ar5_forecast(spread, steps=_FC_HORIZON)
    z_forecast = [_spread_to_z(float(s), spread_mean, spread_std) for s in spread_fc]

    # Also get FM direction vote
    try:
        fm_dir = float(tfm_direction(spread, current_z))
    except Exception:
        fm_dir = 0.0

    # ── Chronos / bootstrap — P10/P90 spread → z-score band ─────────────────
    try:
        p10, p90 = _bootstrap_uncertainty(spread, steps=_FC_HORIZON)
        z_p10 = _spread_to_z(p10, spread_mean, spread_std)
        z_p90 = _spread_to_z(p90, spread_mean, spread_std)
    except Exception:
        z_p10 = current_z - 0.5
        z_p90 = current_z + 0.5

    # For a 5-day cone, linearly interpolate P10/P90 from current_z to endpoints.
    # The uncertainty widens over the horizon.
    z_p10_5d = [
        round(current_z + (z_p10 - current_z) * (i + 1) / _FC_HORIZON, 4)
        for i in range(_FC_HORIZON)
    ]
    z_p90_5d = [
        round(current_z + (z_p90 - current_z) * (i + 1) / _FC_HORIZON, 4)
        for i in range(_FC_HORIZON)
    ]

    # FM size multiplier from Chronos
    try:
        fm_unc_mult = float(chronos_size(spread))
    except Exception:
        fm_unc_mult = 1.0

    # ── Kronos / EWMA — vol regime ────────────────────────────────────────────
    try:
        regime_mult = float(kronos_regime(prices_a, prices_b, hedge_ratio))
        vol_regime = "high" if regime_mult < 1.0 else "normal"
    except Exception:
        vol_regime = "normal"

    return {
        "current_z": current_z,
        "z_forecast_5d": [round(z, 4) for z in z_forecast],
        "z_p10_5d": z_p10_5d,
        "z_p90_5d": z_p90_5d,
        "vol_regime": vol_regime,
        "fm_direction": fm_dir,
        "fm_uncertainty_mult": fm_unc_mult,
    }


def generate_forecasts() -> dict:
    """
    Generate FM overlays for all deployed pairs.

    Returns a dict that will be written to research/fm_forecasts.json.
    """
    passed = _gate_passed()
    if not passed:
        log.info("FM gate has not passed — writing empty overlays.")
        return {
            "generated_at": datetime.now().isoformat(),
            "gate_passed": False,
            "pairs": {},
        }

    pairs = load_pairs_from_config()
    if not pairs:
        log.error("No pairs in config — aborting.")
        return {
            "generated_at": datetime.now().isoformat(),
            "gate_passed": False,
            "pairs": {},
        }

    pair_forecasts: dict = {}
    for pair in pairs:
        log.info("Generating FM overlays for %s …", pair.pair_id)
        prices_a, prices_b = _load_price_series(pair.symbol_a, pair.symbol_b, _LOOKBACK)
        if prices_a.size < _Z_WINDOW + 10:
            log.warning("Insufficient data for %s — skipping", pair.pair_id)
            continue
        try:
            pair_forecasts[pair.pair_id] = _forecast_pair(
                pair.pair_id, prices_a, prices_b, pair.hedge_ratio
            )
        except Exception as exc:
            log.error("Failed forecast for %s: %s", pair.pair_id, exc)

    result = {
        "generated_at": datetime.now().isoformat(),
        "gate_passed": True,
        "pairs": pair_forecasts,
    }
    return result


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    )
    _OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = generate_forecasts()
    with open(_OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    log.info("FM forecasts written to %s", _OUTPUT_PATH)


if __name__ == "__main__":
    main()
