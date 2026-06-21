"""
Smart Money / FII Signal — Strategy B Signal Enhancement (Priority 4-B).

Fetches NSE bulk deal data for the last 30 calendar days, isolates FPI/FII
transactions, and computes a rolling 20-day net-buy-volume z-score per symbol.

z-score interpretation:
  > +1.5 → strong institutional accumulation (positive signal)
  <  0   → net selling or neutral
  < -1.5 → institutional distribution (negative signal)

Data source: NSE bulk deal historical API (requires a live NSE session cookie).
Cache: data/cache/fii_bulk_deals.json  (24-hour TTL)
Graceful degradation: returns empty dict when NSE blocks or is unreachable;
feature defaults to fii_z_score = 0.0 (neutral) for every symbol.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

_CACHE_PATH       = Path("data/cache/fii_bulk_deals.json")
_CACHE_MAX_AGE_H  = 24
_LOOKBACK_DAYS    = 30   # calendar days to fetch for the rolling window
_ROLLING_DAYS     = 20   # trading days for the rolling net z-score
_FII_CATEGORIES   = {"FPI", "FII", "FPI-CORP", "FPI-IND"}

_NSE_HOME     = "https://www.nseindia.com/"
_NSE_BULK_API = "https://www.nseindia.com/api/historical/bulk-deals"
_NSE_HEADERS  = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36",
    "Accept":          "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer":         "https://www.nseindia.com/",
    "X-Requested-With": "XMLHttpRequest",
}
_REQUEST_TIMEOUT = 20


# ---------------------------------------------------------------------------
# NSE session management
# ---------------------------------------------------------------------------

def _get_nse_session():
    """
    Build an httpx session with NSE cookies.
    Returns None if httpx is unavailable or NSE is unreachable.
    """
    try:
        import httpx
    except ImportError:
        log.warning("smart_money: httpx not installed — FII signal unavailable")
        return None

    try:
        with httpx.Client(headers=_NSE_HEADERS, timeout=_REQUEST_TIMEOUT, follow_redirects=True) as c:
            c.get(_NSE_HOME)   # establishes cookies
        session = httpx.Client(headers=_NSE_HEADERS, timeout=_REQUEST_TIMEOUT, follow_redirects=True)
        session.get(_NSE_HOME)  # fill cookies on the persistent client
        return session
    except Exception as exc:
        log.warning("smart_money: could not establish NSE session (%s)", exc)
        return None


# ---------------------------------------------------------------------------
# Bulk deal data fetcher
# ---------------------------------------------------------------------------

def _date_range_for_fetch() -> tuple[str, str]:
    """Return (from_date, to_date) as 'DD-MM-YYYY' strings."""
    to_dt   = date.today()
    from_dt = to_dt - timedelta(days=_LOOKBACK_DAYS)
    fmt = "%d-%m-%Y"
    return from_dt.strftime(fmt), to_dt.strftime(fmt)


def _fetch_bulk_deals(session) -> list[dict[str, Any]]:
    """
    Fetch NSE bulk deal records for the last LOOKBACK_DAYS.
    Returns raw list of deal dicts from the API, or [] on failure.
    """
    from_d, to_d = _date_range_for_fetch()
    url = f"{_NSE_BULK_API}?from={from_d}&to={to_d}"
    try:
        resp = session.get(url)
        resp.raise_for_status()
        payload = resp.json()
        records = payload.get("data", [])
        if not isinstance(records, list):
            log.warning("smart_money: unexpected API shape — 'data' is not a list")
            return []
        log.info("smart_money: fetched %d bulk deal records (%s → %s)", len(records), from_d, to_d)
        return records
    except Exception as exc:
        log.warning("smart_money: bulk deal fetch failed (%s) — returning empty", exc)
        return []


# ---------------------------------------------------------------------------
# Cache management
# ---------------------------------------------------------------------------

def _load_cache() -> list[dict[str, Any]] | None:
    """Return cached records if file exists and is < 24 hours old."""
    if not _CACHE_PATH.exists():
        return None
    try:
        raw = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        fetched_at = datetime.fromisoformat(raw.get("fetched_at", "1970-01-01"))
        age_hours = (datetime.now() - fetched_at).total_seconds() / 3600.0
        if age_hours >= _CACHE_MAX_AGE_H:
            log.debug("smart_money: cache is %.1f hours old — will refresh", age_hours)
            return None
        return raw.get("records", [])
    except (json.JSONDecodeError, KeyError, ValueError, OSError):
        return None


def _save_cache(records: list[dict[str, Any]]) -> None:
    _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {"fetched_at": datetime.now().isoformat(), "records": records}
    _CACHE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Signal computation
# ---------------------------------------------------------------------------

def _compute_fii_z_scores(records: list[dict[str, Any]]) -> dict[str, float]:
    """
    From raw bulk deal records, compute rolling-20-day net FII volume z-score
    per symbol.

    Returns {symbol: z_score}.  Symbols not present in FII data return 0.0.
    """
    if not records:
        return {}

    # Build per-symbol daily net-buy series
    # Record keys: tradeDate, symbol, clientName, dealType, quantity, price, category
    daily_net: dict[str, dict[str, float]] = {}  # symbol → {date_str: net_qty}

    for rec in records:
        sym      = str(rec.get("symbol", "")).strip().upper()
        category = str(rec.get("category", "")).strip().upper()
        deal     = str(rec.get("dealType", rec.get("buySell", ""))).strip().upper()
        qty_raw  = rec.get("quantity", rec.get("qty", 0))

        if not sym or category not in _FII_CATEGORIES:
            continue

        try:
            qty = float(str(qty_raw).replace(",", ""))
        except (ValueError, TypeError):
            continue

        trade_date = str(rec.get("tradeDate", rec.get("mTDATE", ""))).strip()
        if not trade_date:
            continue

        if sym not in daily_net:
            daily_net[sym] = {}

        signed = qty if deal == "BUY" else -qty
        daily_net[sym][trade_date] = daily_net[sym].get(trade_date, 0.0) + signed

    if not daily_net:
        return {}

    z_scores: dict[str, float] = {}

    for sym, date_map in daily_net.items():
        series = np.array(list(date_map.values()), dtype=float)

        if len(series) < 3:
            z_scores[sym] = 0.0
            continue

        tail = series[-_ROLLING_DAYS:] if len(series) >= _ROLLING_DAYS else series
        mu  = float(np.mean(tail))
        std = float(np.std(tail))
        last = series[-1]

        if std < 1e-9:
            z_scores[sym] = 0.0
        else:
            z_scores[sym] = round((last - mu) / std, 4)

    log.info(
        "smart_money: FII z-scores computed for %d symbols (%d had FII activity)",
        len(z_scores), len(daily_net),
    )
    return z_scores


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_fii_z_scores() -> dict[str, float]:
    """
    Return FII net-buy z-scores for all NSE symbols found in today's bulk deal data.

    Uses a 24-hour file cache.  Returns {} on any error (callers default to 0.0).
    """
    cached = _load_cache()
    if cached is not None:
        log.debug("smart_money: using cached bulk deal data (%d records)", len(cached))
        return _compute_fii_z_scores(cached)

    session = _get_nse_session()
    if session is None:
        return {}

    try:
        records = _fetch_bulk_deals(session)
    finally:
        try:
            session.close()
        except Exception:
            pass

    if records:
        _save_cache(records)

    return _compute_fii_z_scores(records)
