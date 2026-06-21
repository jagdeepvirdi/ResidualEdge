"""
Unified Conviction Engine.

Aggregates signals across:
  - Strategy A: residual z-score outlier (|z| >= 2.0)
  - Strategy B: top-15 Elastic-Net quality rank
  - Strategy E: part of any active statistical arbitrage pair signal (LONG/SHORT)
  - Macro: sector scoring regime is POSITIVE

Tiers:
  - 3–4 votes = HIGH
  - 2 votes = MEDIUM
  - 0-1 votes = LOW
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, TypedDict
from pydantic import BaseModel

from sqlalchemy import select

import config
from db.connection import get_engine
from db.models import equities
from publisher import publish_event

log = logging.getLogger(__name__)

_PATH_A = Path("data/signals/strategy_a_latest.json")
_PATH_B = Path("data/signals/strategy_b_latest.json")
_PATH_E = Path("data/signals/strategy_e_latest.json")
_PATH_M = Path("data/signals/sector_regime.json")
_PATH_CONVICTION = Path("data/signals/conviction_latest.json")


class ConvictionResult(BaseModel):
    symbol: str
    votes: int
    tier: str
    voters: list[str]
    details: dict[str, Any]


def _load_json_or_empty(path: Path) -> Any:
    if not path.exists():
        return {} if path.suffix == ".json" and not path.name.endswith("list") else []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        log.warning("Failed to load JSON from %s: %s", path, exc)
        return {} if path.suffix == ".json" and not path.name.endswith("list") else []


def _get_universe_equities() -> list[dict]:
    """Retrieve all symbols and sectors from equities table."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            rows = conn.execute(
                select(equities.c.symbol, equities.c.sector)
            ).fetchall()
        return [{"symbol": r.symbol, "sector": r.sector} for r in rows]
    except Exception as exc:
        log.error("Failed to load equities universe for conviction engine: %s", exc)
        return []


def run_conviction_pipeline() -> list[ConvictionResult]:
    """
    Run the conviction engine, save results to JSON, and broadcast via SSE.
    """
    log.info("Conviction Engine: starting conviction aggregation")
    publish_event("Conviction Engine", "running", message="Aggregating strategy signals")

    try:
        # Load signal states from disk
        signals_a = _load_json_or_empty(_PATH_A)  # dict: symbol -> {z_score, beta}
        signals_b = _load_json_or_empty(_PATH_B)  # dict: symbol -> {score, current_price, div_yield}
        signals_e = _load_json_or_empty(_PATH_E)  # list: list of dicts: {pair_id, symbol_a, symbol_b, z_score, signal}
        regime_m = _load_json_or_empty(_PATH_M)    # dict: {last_updated, is_stale, sectors: {name -> {score, label, ...}}}

        # 1. Parse Strategy A voters
        vote_a_symbols = set()
        z_threshold = getattr(config, "STRATEGY_A_Z_THRESHOLD", 2.0)
        for sym, data in signals_a.items():
            z = abs(data.get("z_score", 0.0))
            if z >= z_threshold:
                vote_a_symbols.add(sym)

        # 2. Parse Strategy B voters (top-15 score)
        # Sort signals_b by score descending
        sorted_b = sorted(signals_b.items(), key=lambda x: x[1].get("score", 0.0), reverse=True)
        top_15_b = {sym for sym, _ in sorted_b[:config.STRATEGY_B_TOP_N]}

        # 3. Parse Strategy E voters
        vote_e_symbols = set()
        for pair in signals_e:
            pair_sig = pair.get("signal", "HOLD")
            if pair_sig in ("LONG_A_SHORT_B", "SHORT_A_LONG_B"):
                vote_e_symbols.add(pair.get("symbol_a"))
                vote_e_symbols.add(pair.get("symbol_b"))

        # 4. Parse Macro voters
        positive_sectors = set()
        if regime_m and "sectors" in regime_m:
            for sec, info in regime_m["sectors"].items():
                if info.get("label") == "POSITIVE":
                    positive_sectors.add(sec)

        # Load universe
        universe = _get_universe_equities()
        results: list[ConvictionResult] = []

        for item in universe:
            sym = item["symbol"]
            sec = item["sector"]

            voters = []
            details = {}

            # Check Strategy A
            if sym in vote_a_symbols:
                voters.append("Strategy A")
                details["strategy_a_z"] = signals_a[sym].get("z_score")

            # Check Strategy B
            if sym in top_15_b:
                voters.append("Strategy B")
                details["strategy_b_score"] = signals_b[sym].get("score")

            # Check Strategy E
            if sym in vote_e_symbols:
                voters.append("Strategy E")
                # find the pair signal
                for pair in signals_e:
                    if sym in (pair.get("symbol_a"), pair.get("symbol_b")):
                        details["strategy_e_pair"] = pair.get("pair_id")
                        details["strategy_e_signal"] = pair.get("signal")
                        break

            # Check Macro
            if sec and sec in positive_sectors:
                voters.append("Macro")
                details["macro_sector"] = sec
                details["macro_score"] = regime_m["sectors"][sec].get("score")

            votes = len(voters)
            if votes >= 3:
                tier = "HIGH"
            elif votes == 2:
                tier = "MEDIUM"
            elif votes == 1:
                tier = "LOW"
            else:
                tier = "NONE"

            # We only track symbols with at least 1 vote for details / leaderboard
            if votes > 0:
                results.append(
                    ConvictionResult(
                        symbol=sym,
                        votes=votes,
                        tier=tier,
                        voters=voters,
                        details=details,
                    )
                )

        # Sort results: high votes first, then alphabetically
        results.sort(key=lambda x: (-x.votes, x.symbol))

        # Save latest conviction to file
        _PATH_CONVICTION.parent.mkdir(parents=True, exist_ok=True)
        with open(_PATH_CONVICTION, "w", encoding="utf-8") as f:
            f.write(json.dumps([r.model_dump() for r in results], indent=2))
        log.info("Saved latest conviction results to %s", _PATH_CONVICTION)

        # Broadcast via SSE
        from publisher import _fire_and_forget
        top_10 = [r.model_dump() for r in results if r.tier == "HIGH"][:10]
        # If less than 10 HIGH, fill with MEDIUM
        if len(top_10) < 10:
            mediums = [r.model_dump() for r in results if r.tier == "MEDIUM"]
            top_10.extend(mediums[:10 - len(top_10)])

        payload = {
            "conviction": top_10,
            "total_scored": len(results),
        }
        _fire_and_forget(f"{config.SSE_SERVER_URL}/publish/conviction", payload)

        msg = f"conviction aggregated: {len(top_10)} top candidates"
        publish_event("Conviction Engine", "done", rows_processed=len(results), message=msg)
        log.info("Conviction engine pipeline complete — %s", msg)
        return results

    except Exception as exc:
        log.exception("Conviction Engine pipeline failed")
        publish_event("Conviction Engine", "error", message=str(exc))
        raise
