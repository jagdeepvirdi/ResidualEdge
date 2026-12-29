"""
Thin clients that POST events to the Phase 0 SSE server.
Non-fatal: if the SSE server is down, pipeline stages continue unaffected.

All HTTP calls run in a background ThreadPoolExecutor (fire-and-forget) so
that slow or unavailable SSE servers never block the pipeline thread.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import TYPE_CHECKING

import httpx

import config

if TYPE_CHECKING:
    from backtest.engine import BacktestResult
    from strategy_a.engine import StrategyASnapshot
    from strategy_b.engine import StrategyBSnapshot

log = logging.getLogger(__name__)

# 2 threads is enough — events are infrequent and small
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="sse_pub")


def _auth_headers() -> dict[str, str]:
    if config.SSE_INTERNAL_TOKEN:
        return {"X-Internal-Token": config.SSE_INTERNAL_TOKEN}
    return {}


def _fire_and_forget(url: str, payload: dict, timeout: float = 5.0) -> None:
    """Submit an HTTP POST to the executor; never blocks the caller."""

    def _do() -> None:
        try:
            with httpx.Client(timeout=timeout) as client:
                client.post(url, json=payload, headers=_auth_headers())
        except Exception as exc:
            log.warning("SSE publish failed (non-fatal): %s", exc)

    _executor.submit(_do)


def publish_event(
    stage: str,
    status: str,
    rows_processed: int = 0,
    message: str = "",
) -> None:
    payload = {
        "stage": stage,
        "status": status,
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "rows_processed": rows_processed,
        "message": message,
    }
    _fire_and_forget(f"{config.SSE_SERVER_URL}/publish", payload)


def publish_backtest_state(result: BacktestResult) -> None:
    """Serialize a BacktestResult and POST it to /publish/backtest."""

    def _stats(s: object) -> dict:
        return {
            "information_ratio": getattr(s, "information_ratio"),
            "max_drawdown_pct": getattr(s, "max_drawdown_pct"),
            "max_drawdown_days": getattr(s, "max_drawdown_days"),
            "sharpe_30d": getattr(s, "sharpe_30d"),
            "alpha_vs_nifty_pct": getattr(s, "alpha_vs_nifty_pct"),
        }

    payload = {
        "strat_a": _stats(result.strat_a),
        "strat_b": _stats(result.strat_b),
        "nav": [
            {
                "date": p.date,
                "strat_a": p.strat_a,
                "strat_b": p.strat_b,
                "nifty": p.nifty,
            }
            for p in result.nav
        ],
        "start_date": result.start_date,
        "end_date": result.end_date,
        "n_days": result.n_days,
        "computed_at": result.computed_at,
    }
    _fire_and_forget(f"{config.SSE_SERVER_URL}/publish/backtest", payload, timeout=10.0)


def publish_strategy_b_state(snapshot: StrategyBSnapshot) -> None:
    """Serialize a StrategyBSnapshot and POST it to /publish/strategy_b."""
    payload = {
        "holdings": [
            {
                "tkr": h.symbol,
                "score": round(h.score, 4),
                "wt": round(h.weight * 100, 2),  # frontend expects percent
                "pnl": 0.0,  # populated in Phase 4
                # 2-D per-holding fields
                "invested_rs": round(h.notional, 2),
                "current_value_rs": round(
                    h.notional, 2
                ),  # same until live prices arrive in Phase 3
                "qty": int(h.notional / h.current_price) if h.current_price else None,
                "avg_buy_price": round(h.current_price, 2) if h.current_price else None,
                "last_price": round(h.current_price, 2) if h.current_price else None,
                # Priority 4-C: Kelly fraction (same value for all holdings; strategy-level)
                "kelly_f": round(getattr(h, "kelly_fraction", 0.0), 4),
            }
            for h in snapshot.holdings
        ],
        "dividends": [
            {
                "tkr": d.symbol,
                "ex": d.ex_label,
                "amt": round(
                    d.amount_per_share
                    * next(
                        (
                            h.notional / h.current_price if h.current_price else 0.0
                            for h in snapshot.holdings
                            if h.symbol == d.symbol
                        ),
                        0.0,
                    ),
                    2,
                ),
                "status": d.status,
            }
            for d in snapshot.dividends
        ],
        "capital": snapshot.capital,
        # 2-D capital ledger fields (None until live broker data arrives in Phase 3)
        "seed_capital": getattr(snapshot, "seed_capital", None),
        "topups_total": getattr(snapshot, "topups_total", None),
        "total_invested": getattr(snapshot, "total_invested", None),
        "idle_cash": getattr(snapshot, "idle_cash", None),
        "unrealised_pnl": getattr(snapshot, "unrealised_pnl", None),
        "realised_pnl": getattr(snapshot, "realised_pnl", None),
        "dividend_income": getattr(snapshot, "dividend_income", None),
        "total_return_pct": getattr(snapshot, "total_return_pct", None),
    }
    _fire_and_forget(f"{config.SSE_SERVER_URL}/publish/strategy_b", payload)


def publish_gatekeeper_state(
    results: list,
    var_95_1d: float = 0.0,
    auto_halt: bool = False,
    auto_halt_reason: str = "",
    sector_concentration: list[dict] | None = None,
    holdings_error: str = "",
) -> None:
    """Serialize a list of GatekeeperResult and POST to /publish/gatekeeper.

    Args:
        results:               List of GatekeeperResult objects.
        var_95_1d:             1-day 95% portfolio VaR in ₹ (positive amount).
        auto_halt:             True when intraday circuit breaker has fired.
        auto_halt_reason:      Human-readable reason string for the auto-halt.
        sector_concentration:  list of {sector, pct, breached} dicts.
    """
    payload = {
        "rows": [
            {
                "symbol": r.symbol,
                "vol_14d": round(r.vol_14d, 2),
                "threshold": round(r.threshold, 2),
                "kelly_f": round(r.kelly_f, 4),
                "half_kelly": round(r.half_kelly, 4),
                "is_blocked": r.is_blocked,
                "reason": r.reason,
            }
            for r in results
        ],
        "checked_at": datetime.now().strftime("%H:%M:%S"),
        "var_95_1d": round(var_95_1d, 2),
        "auto_halt": auto_halt,
        "auto_halt_reason": auto_halt_reason,
        "sector_concentration": sector_concentration or [],
        "holdings_error": holdings_error,
    }
    _fire_and_forget(f"{config.SSE_SERVER_URL}/publish/gatekeeper", payload)


def publish_strategy_e_state(snapshot: object) -> None:
    """Serialize a StrategyESnapshot and POST it to /publish/strategy_e."""
    payload = {
        "signals": [
            {
                "pair_id": s.pair_id,
                "symbol_a": s.symbol_a,
                "symbol_b": s.symbol_b,
                "z_score": round(s.z_score, 4),
                "signal": s.signal,
                "spread": round(s.spread, 4),
                "spread_mean": round(s.spread_mean, 4),
                "spread_std": round(s.spread_std, 4),
                "z_history": getattr(s, "z_history", None) or [],
                "half_life": getattr(s, "half_life", 0.0),
                "oos_sharpe": getattr(s, "oos_sharpe", 0.0),
                "is_psu": getattr(s, "is_psu", False),
                "entry_z_threshold": getattr(s, "entry_z", 2.0),
                "exit_z_threshold": getattr(s, "exit_z", 0.5),
                "stop_z_threshold": getattr(s, "stop_z", 3.5),
            }
            for s in getattr(snapshot, "signals", [])
        ],
        "positions": getattr(snapshot, "positions", []),
        "n_pairs": getattr(snapshot, "n_pairs", 0),
        "n_active": getattr(snapshot, "n_active", 0),
        "n_entered": getattr(snapshot, "n_entered", 0),
        "n_closed": getattr(snapshot, "n_closed", 0),
    }
    _fire_and_forget(f"{config.SSE_SERVER_URL}/publish/strategy_e", payload)


def publish_coint_health(results: list) -> None:
    """Serialize HealthResult list and POST to /publish/coint_health."""
    payload = {
        "results": [
            {
                "pair_id": r.pair_id,
                "symbol_a": r.symbol_a,
                "symbol_b": r.symbol_b,
                "p_value": round(r.p_value, 6),
                "is_healthy": r.is_healthy,
                "checked_at": r.checked_at,
            }
            for r in results
        ],
        "any_unhealthy": any(not r.is_healthy for r in results),
    }
    _fire_and_forget(f"{config.SSE_SERVER_URL}/publish/coint_health", payload)


def publish_ticker_status(status: str, message: str = "") -> None:
    """Publish a KiteTicker connection status event to the SSE stream."""
    payload = {
        "status": status,
        "message": message,
        "timestamp": datetime.now().strftime("%H:%M:%S"),
    }
    _fire_and_forget(f"{config.SSE_SERVER_URL}/publish/ticker_status", payload)


def publish_strategy_a_state(snapshot: StrategyASnapshot) -> None:
    """Serialize a StrategyASnapshot and POST it to /publish/strategy_a."""
    payload = {
        "scatter": [{"z": round(z, 4)} for z in snapshot.scatter_z],
        "pairs": [
            {
                "long": p.long_symbol,
                "short": p.short_symbol,
                "z": round(p.z_score, 3),
                "beta": round(p.pair_beta, 3),
                "pnl": round(p.pnl, 2),
            }
            for p in snapshot.pairs
        ],
        "beta": snapshot.portfolio_beta,
        "n_outliers": snapshot.n_outliers,
        "n_symbols": snapshot.n_symbols,
    }
    _fire_and_forget(f"{config.SSE_SERVER_URL}/publish/strategy_a", payload)
