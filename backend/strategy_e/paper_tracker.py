"""
Strategy E — Paper Position Tracker.

Maintains open paper positions in the strategy_e_positions DB table.
Records closed-position outcomes to data/signals/strategy_e_outcomes.json
for ongoing out-of-sample performance tracking.

SAFETY GUARANTEE:
    STRATEGY_E_LIVE_ORDERS_ENABLED = False  (module-level constant, hardcoded)

    This value is NEVER read from env vars and NEVER modifiable at runtime.
    Any execution path that calls a broker order endpoint is blocked by
    _assert_paper_only(), which raises RuntimeError unconditionally when
    the flag is True.

    This module must never import kiteconnect or any broker SDK.
    Integration test: backend/tests/test_strategy_e_safety.py
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# SAFETY CONSTANT — hardcoded False; never from env; never modifiable at runtime
# ---------------------------------------------------------------------------
STRATEGY_E_LIVE_ORDERS_ENABLED: bool = False

_OUTCOMES_PATH = Path("data/signals/strategy_e_outcomes.json")


def _assert_paper_only() -> None:
    """Raises RuntimeError if STRATEGY_E_LIVE_ORDERS_ENABLED is ever True."""
    if STRATEGY_E_LIVE_ORDERS_ENABLED:
        raise RuntimeError(
            "Strategy E attempted to place a live order. "
            "STRATEGY_E_LIVE_ORDERS_ENABLED must always be False. "
            "This is a safety violation — aborting."
        )


# ---------------------------------------------------------------------------
# Outcomes JSON helpers
# ---------------------------------------------------------------------------

def _ensure_outcomes_file() -> None:
    _OUTCOMES_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not _OUTCOMES_PATH.exists():
        _OUTCOMES_PATH.write_text("[]", encoding="utf-8")


def _load_outcomes() -> list[dict]:
    _ensure_outcomes_file()
    try:
        return json.loads(_OUTCOMES_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def _save_outcomes(outcomes: list[dict]) -> None:
    _OUTCOMES_PATH.parent.mkdir(parents=True, exist_ok=True)
    _OUTCOMES_PATH.write_text(json.dumps(outcomes, indent=2, default=str), encoding="utf-8")


def _record_outcome(
    pair_id: str,
    entry_date: str,
    exit_date: str,
    entry_z: float,
    exit_z: float,
    pnl_pct: float,
    exit_reason: str,
) -> None:
    """Append a closed-trade outcome for OOS performance tracking."""
    outcomes = _load_outcomes()
    outcomes.append({
        "pair_id":     pair_id,
        "entry_date":  entry_date,
        "exit_date":   exit_date,
        "entry_z":     round(entry_z, 4),
        "exit_z":      round(exit_z, 4),
        "pnl_pct":     round(pnl_pct, 6),
        "exit_reason": exit_reason,
    })
    _save_outcomes(outcomes)
    log.info("Outcome recorded: %s  exit=%s  pnl=%.4f%%  reason=%s",
             pair_id, exit_date, pnl_pct * 100, exit_reason)


# ---------------------------------------------------------------------------
# Position operations
# ---------------------------------------------------------------------------

def open_position(
    pair_id: str,
    side: str,
    entry_z: float,
    entry_spread: float,
    notional: float,
) -> int | None:
    """
    Record a new paper position in strategy_e_positions DB.

    Returns DB row id on success, None on failure.
    Never calls a broker endpoint.
    """
    _assert_paper_only()
    try:
        from sqlalchemy import insert
        from db.connection import get_engine
        from db.models import strategy_e_positions

        engine = get_engine()
        with engine.begin() as conn:
            result = conn.execute(
                insert(strategy_e_positions).values(
                    pair_id=pair_id,
                    side=side,
                    entry_date=date.today(),
                    entry_spread=round(entry_spread, 4),
                    entry_z=round(entry_z, 4),
                    current_z=round(entry_z, 4),
                    unrealised_pnl=0.0,
                    status="open",
                    notional=round(notional, 2),
                    updated_at=datetime.utcnow(),
                )
            )
        row_id = result.inserted_primary_key[0] if result.inserted_primary_key else None
        log.info("Paper position opened: %s %s  z=%.3f  notional=₹%.2f  id=%s", pair_id, side, entry_z, notional, row_id)
        if row_id:
            try:
                from notifier import notify_strategy_e_enter
                notify_strategy_e_enter(pair_id, entry_z, side)
            except Exception as _exc:
                log.debug("Notification skipped: %s", _exc)
        return row_id
    except Exception as exc:
        log.error("open_position(%s) failed: %s", pair_id, exc)
        return None



def close_position(
    position_id: int,
    exit_z: float,
    exit_spread: float,
    exit_reason: str,
    notional: float,
) -> float | None:
    """
    Close a paper position, compute net P&L, update DB, append to outcomes JSON.

    Returns net ₹ P&L on success, None on failure.
    """
    _assert_paper_only()
    try:
        from sqlalchemy import select, update
        from db.connection import get_engine
        from db.models import strategy_e_positions
        from strategy_e.fo_mechanics import net_pnl

        engine = get_engine()
        with engine.connect() as conn:
            row = conn.execute(
                select(strategy_e_positions)
                .where(strategy_e_positions.c.id == position_id)
            ).fetchone()

        if row is None:
            log.error("close_position: id=%d not found", position_id)
            return None
        if row.status != "open":
            log.warning("close_position: id=%d already closed (%s)", position_id, row.status)
            return None

        entry_spread = float(row.entry_spread or 0.0)
        sign = 1.0 if row.side == "LONG_A_SHORT_B" else -1.0
        gross_pnl = sign * (exit_spread - entry_spread)
        pos_notional = float(row.notional) if row.notional is not None else notional
        pnl_net   = net_pnl(gross_pnl, pos_notional)
        pnl_pct   = gross_pnl / (abs(entry_spread) + 1e-9)


        with engine.begin() as conn:
            conn.execute(
                update(strategy_e_positions)
                .where(strategy_e_positions.c.id == position_id)
                .values(
                    status="closed",
                    exit_date=date.today(),
                    exit_reason=exit_reason,
                    current_z=round(exit_z, 4),
                    unrealised_pnl=round(pnl_net, 2),
                    pnl_pct=round(pnl_pct, 6),
                    updated_at=datetime.utcnow(),
                )
            )

        log.info(
            "Paper position closed: id=%d  %s  reason=%s  exit_z=%.3f  net_pnl=₹%.2f",
            position_id, row.pair_id, exit_reason, exit_z, pnl_net,
        )
        try:
            from notifier import notify_strategy_e_exit
            notify_strategy_e_exit(row.pair_id, exit_reason, pnl_pct)
        except Exception as _exc:
            log.debug("Notification skipped: %s", _exc)
        _record_outcome(
            pair_id=row.pair_id,
            entry_date=str(row.entry_date),
            exit_date=str(date.today()),
            entry_z=float(row.entry_z or 0.0),
            exit_z=exit_z,
            pnl_pct=pnl_pct,
            exit_reason=exit_reason,
        )
        return pnl_net
    except Exception as exc:
        log.error("close_position(id=%d) failed: %s", position_id, exc)
        return None


def get_open_positions() -> list[dict[str, Any]]:
    """Return all open Strategy E paper positions."""
    _assert_paper_only()
    try:
        from sqlalchemy import select
        from db.connection import get_engine
        from db.models import strategy_e_positions

        engine = get_engine()
        with engine.connect() as conn:
            rows = conn.execute(
                select(strategy_e_positions)
                .where(strategy_e_positions.c.status == "open")
                .order_by(strategy_e_positions.c.entry_date.desc())
            ).fetchall()

        return [
            {
                "id":             r.id,
                "pair_id":        r.pair_id,
                "side":           r.side,
                "entry_date":     str(r.entry_date),
                "entry_spread":   float(r.entry_spread or 0.0),
                "entry_z":        float(r.entry_z or 0.0),
                "current_z":      float(r.current_z or 0.0),
                "unrealised_pnl": float(r.unrealised_pnl or 0.0),
                "status":         r.status,
                "notional":       float(r.notional) if r.notional is not None else 25000.0,
            }
            for r in rows
        ]
    except Exception as exc:
        log.error("get_open_positions() failed: %s", exc)
        return []



def update_position_z(position_id: int, current_z: float, unrealised_pnl: float) -> None:
    """Update current z-score and unrealised P&L on an open position."""
    _assert_paper_only()
    try:
        from sqlalchemy import update
        from db.connection import get_engine
        from db.models import strategy_e_positions

        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                update(strategy_e_positions)
                .where(strategy_e_positions.c.id == position_id)
                .where(strategy_e_positions.c.status == "open")
                .values(
                    current_z=round(current_z, 4),
                    unrealised_pnl=round(unrealised_pnl, 2),
                    updated_at=datetime.utcnow(),
                )
            )
    except Exception as exc:
        log.error("update_position_z(id=%d) failed: %s", position_id, exc)


def _get_symbols_sectors(symbols: list[str]) -> dict[str, str]:
    """Return {symbol: sector} from equities table."""
    try:
        from db.models import equities
        from db.connection import get_engine
        from sqlalchemy import select
        engine = get_engine()
        with engine.connect() as conn:
            rows = conn.execute(
                select(equities.c.symbol, equities.c.sector)
                .where(equities.c.symbol.in_(symbols))
            ).fetchall()
        return {r.symbol: r.sector for r in rows if r.sector}
    except Exception as exc:
        log.warning("Failed to fetch sectors from DB: %s", exc)
        return {}


def process_signals(
    signals: list,
    notional_per_leg: float = 25000.0,
) -> tuple[int, int]:
    """
    Process PairSignals against the current open positions.

    - LONG_A_SHORT_B / SHORT_A_LONG_B + no open position → open_position()
    - EXIT / STOP + open position → close_position()
    - HOLD or LONG/SHORT + existing open position → update_position_z()

    Returns:
        (n_opened, n_closed)
    """
    _assert_paper_only()

    # Load sector regimes to apply the 0.5x position sizing penalty on NEGATIVE sectors
    from macro.sector_scores import load_sector_regime
    regime = load_sector_regime()
    negative_sectors = set()
    if regime and "sectors" in regime:
        negative_sectors = {
            sec for sec, info in regime["sectors"].items()
            if info.get("label") == "NEGATIVE"
        }

    # Fetch sectors of all symbols involved
    symbols_to_check = []
    for sig in signals:
        symbols_to_check.extend([sig.symbol_a, sig.symbol_b])
    sectors_map = _get_symbols_sectors(list(set(symbols_to_check)))

    open_positions = get_open_positions()
    open_by_pair   = {p["pair_id"]: p for p in open_positions}
    n_opened = 0
    n_closed = 0

    from strategy_e.fo_mechanics import net_pnl

    for sig in signals:
        existing = open_by_pair.get(sig.pair_id)

        # Compute dynamic entry notional (sized down if both legs are in negative sectors)
        sec_a = sectors_map.get(sig.symbol_a)
        sec_b = sectors_map.get(sig.symbol_b)
        both_negative = (sec_a in negative_sectors) and (sec_b in negative_sectors)

        current_notional = notional_per_leg
        if both_negative:
            current_notional = notional_per_leg * 0.5
            log.info("Sector regime: both legs in NEGATIVE sectors (%s in %s, %s in %s). Sizing down Strategy E pair %s notional to ₹%.2f",
                     sig.symbol_a, sec_a, sig.symbol_b, sec_b, sig.pair_id, current_notional)

        if sig.signal in ("LONG_A_SHORT_B", "SHORT_A_LONG_B"):
            if existing is None:
                row_id = open_position(
                    pair_id=sig.pair_id,
                    side=sig.signal,
                    entry_z=sig.z_score,
                    entry_spread=sig.spread,
                    notional=current_notional,
                )
                if row_id:
                    n_opened += 1
            else:
                pos_notional = existing.get("notional", notional_per_leg)
                gross = (1.0 if existing["side"] == "LONG_A_SHORT_B" else -1.0) * (
                    sig.spread - existing["entry_spread"]
                )
                pnl_net = net_pnl(gross, pos_notional)
                update_position_z(existing["id"], sig.z_score, pnl_net)

        elif sig.signal in ("EXIT", "STOP"):
            if existing is not None:
                reason = "exit_z" if sig.signal == "EXIT" else "stop_z"
                pos_notional = existing.get("notional", notional_per_leg)
                pnl = close_position(
                    position_id=existing["id"],
                    exit_z=sig.z_score,
                    exit_spread=sig.spread,
                    exit_reason=reason,
                    notional=pos_notional,
                )
                if pnl is not None:
                    n_closed += 1

        elif sig.signal == "HOLD" and existing is not None:
            pos_notional = existing.get("notional", notional_per_leg)
            gross = (1.0 if existing["side"] == "LONG_A_SHORT_B" else -1.0) * (
                sig.spread - existing["entry_spread"]
            )
            pnl_net = net_pnl(gross, pos_notional)
            update_position_z(existing["id"], sig.z_score, pnl_net)

    return n_opened, n_closed

