"""
Downloads the Upstox NSE EQ instrument master, matches against the curated
seed list, assigns liquidity tiers, flags potentially stale ISINs, and writes
v4_symbols_hybrid.json.

Tokens and ISINs are sourced exclusively from the live instrument master —
never hand-guessed or hardcoded.

Usage (standalone):
    python -m strategy_c.watchlist.build_watchlist
    python -m strategy_c.watchlist.build_watchlist --out /tmp/watchlist.json
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any, Callable

import httpx

from strategy_c.watchlist.symbols_seed import (
    LIQUIDITY_TIER,
    SEED_SYMBOLS,
    STALE_REVIEW_FLAGS,
)
import config

log = logging.getLogger(__name__)

# Upstox NSE equity instrument master — all tokens/ISINs sourced from here.
INSTRUMENT_MASTER_URL: str = (
    "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
)

_ISIN_RE = re.compile(r"^IN[A-Z0-9]{10}$")

# Slippage multipliers per tier — stored here for reference; actual use is
# in the Phase 3a cost model. 1.0 = Nifty 50 (tightest), 2.5 = Midcap.
TIER_SLIPPAGE_MULTIPLIER: dict[int, float] = {1: 1.0, 2: 1.5, 3: 2.5}


# ---------------------------------------------------------------------------
# Instrument master download + parse
# ---------------------------------------------------------------------------

def _download_master(url: str = INSTRUMENT_MASTER_URL) -> list[dict[str, Any]]:
    """Download and decompress the Upstox gzipped JSON instrument master."""
    log.info("Downloading Upstox NSE instrument master …")
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
    with gzip.open(io.BytesIO(resp.content)) as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError(
            f"Unexpected instrument master format (expected list, got {type(data).__name__})"
        )
    log.info("Instrument master loaded: %d entries", len(data))
    return data


def _build_lookup(master: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """
    Index the master by trading_symbol, keeping only NSE_EQ segment entries.
    If multiple entries share a symbol (e.g. SME / main board duplication),
    prefer the one whose instrument_key starts with 'NSE_EQ|' (main board).
    """
    lut: dict[str, dict[str, Any]] = {}
    for entry in master:
        segment: str = (entry.get("segment") or entry.get("exchange_segment") or "").strip()
        sym: str = (entry.get("trading_symbol") or entry.get("tradingsymbol") or "").strip()
        if segment != "NSE_EQ" or not sym:
            continue
        existing = lut.get(sym)
        if existing is None:
            lut[sym] = entry
        else:
            # Prefer main-board instrument_key pattern
            ik = entry.get("instrument_key", "")
            if ik.startswith("NSE_EQ|") and not existing.get("instrument_key", "").startswith("NSE_EQ|"):
                lut[sym] = entry
    return lut


# ---------------------------------------------------------------------------
# Watchlist builder
# ---------------------------------------------------------------------------

ProgressCallback = Callable[[int, int, str], None]


def build_watchlist(
    output_path: Path | None = None,
    progress_cb: ProgressCallback | None = None,
    master_url: str = INSTRUMENT_MASTER_URL,
) -> dict[str, Any]:
    """
    Download instrument master, match seed symbols, write JSON.

    Args:
        output_path:  Destination file. Defaults to
                      ``config.STRATEGY_C_DATA_DIR / v4_symbols_hybrid.json``.
        progress_cb:  Optional ``(i, total, symbol)`` callback fired per symbol.
        master_url:   Override the Upstox instrument master URL (test helper).

    Returns a summary dict:
        matched, unmatched, stale_flagged, total, path,
        unmatched_list, stale_list
    """
    if output_path is None:
        output_path = Path(config.STRATEGY_C_DATA_DIR) / "v4_symbols_hybrid.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    master = _download_master(master_url)
    lut = _build_lookup(master)

    symbols_out: list[dict[str, Any]] = []
    unmatched: list[str] = []
    stale_flagged: list[str] = []

    total = len(SEED_SYMBOLS)
    # Deduplicate seed (union across tiers may overlap for some names)
    seen: set[str] = set()

    for i, sym in enumerate(SEED_SYMBOLS, start=1):
        if sym in seen:
            continue
        seen.add(sym)

        if progress_cb:
            progress_cb(i, total, sym)

        entry = lut.get(sym)
        if entry is None:
            log.warning("Symbol %s not found in Upstox master — skipped", sym)
            unmatched.append(sym)
            continue

        isin: str = (entry.get("isin") or "").strip()
        instrument_key: str = (
            entry.get("instrument_key") or entry.get("exchange_token") or ""
        ).strip()
        name: str = (entry.get("name") or entry.get("company_name") or sym).strip()
        tier: int = LIQUIDITY_TIER.get(sym, 3)

        stale = False
        if not _ISIN_RE.match(isin):
            log.warning(
                "Symbol %s has non-standard ISIN '%s' — flagged for review", sym, isin
            )
            stale = True
        if sym in STALE_REVIEW_FLAGS:
            log.info(
                "Symbol %s flagged for stale-ISIN review (recent corp action)", sym
            )
            stale = True
        if stale:
            stale_flagged.append(sym)

        symbols_out.append(
            {
                "symbol":         sym,
                "name":           name,
                # instrument_key is the Upstox token used in candle fetch API calls,
                # e.g. "NSE_EQ|INE002A01018".
                "token":          instrument_key,
                "isin":           isin,
                "liquidity_tier": tier,
                # tier_slippage_mult is informational; the cost model in Phase 3a reads
                # TIER_SLIPPAGE_MULTIPLIER at runtime rather than from this file.
                "tier_slippage_mult": TIER_SLIPPAGE_MULTIPLIER.get(tier, 2.5),
                "stale_review":   stale,
            }
        )

    output_path.write_text(json.dumps(symbols_out, indent=2, ensure_ascii=False))
    log.info(
        "Watchlist written → %s | matched=%d  unmatched=%d  stale_flagged=%d",
        output_path, len(symbols_out), len(unmatched), len(stale_flagged),
    )

    summary = {
        "total":          total,
        "matched":        len(symbols_out),
        "unmatched":      len(unmatched),
        "stale_flagged":  len(stale_flagged),
        "path":           str(output_path),
        "unmatched_list": unmatched,
        "stale_list":     stale_flagged,
    }
    return summary


# ---------------------------------------------------------------------------
# Standalone CLI
# ---------------------------------------------------------------------------

def _main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Build v4_symbols_hybrid.json from Upstox instrument master"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output file path (default: STRATEGY_C_DATA_DIR/v4_symbols_hybrid.json)",
    )
    args = parser.parse_args(argv)

    def _progress(i: int, total: int, sym: str) -> None:
        if i % 25 == 0 or i == total:
            print(f"  {i}/{total}  {sym}", flush=True)

    summary = build_watchlist(output_path=args.out, progress_cb=_progress)
    print(
        f"\nDone. matched={summary['matched']}  "
        f"unmatched={summary['unmatched']}  "
        f"stale_flagged={summary['stale_flagged']}"
    )
    if summary["unmatched_list"]:
        print("Unmatched symbols:", ", ".join(summary["unmatched_list"]))
    if summary["stale_list"]:
        print("Stale-review flags:", ", ".join(summary["stale_list"]))
    print(f"Output: {summary['path']}")


if __name__ == "__main__":
    _main(sys.argv[1:])
