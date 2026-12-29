"""
ResidualEdge SSE pub-sub server  —  port 8765

Pipeline stages POST to /publish; the React frontend subscribes at /events.

Run:
    pip install -r requirements.txt
    uvicorn sse_server:app --host 0.0.0.0 --port 8765 --reload

IMPORTANT — single-worker constraint:
    The subscriber queue fan-out uses a module-level list (_queues).  With
    uvicorn --workers N>1 each OS process gets its own _queues; a POST to
    worker-1 will never reach subscriber queues in worker-2.
    Always run with --workers 1 (the default).  For true horizontal scale,
    replace _queues with a Redis pub/sub fan-out.

Endpoints
---------
GET  /events              — SSE stream (frontend subscribes here)
POST /publish             — push a PipelineEvent to all subscribers
POST /publish/strategy_a  — push Strategy A snapshot
POST /publish/strategy_b  — push Strategy B snapshot
POST /publish/backtest    — push backtest result
GET  /health              — subscriber count + server timestamp
GET  /demo                — fire a fake 12-step pipeline run for testing
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncGenerator

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from execution import halt
from sse_starlette.sse import EventSourceResponse
from routes.portfolio import router as portfolio_router

load_dotenv()

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s"
)
log = logging.getLogger(__name__)

FRONTEND_ORIGIN = "http://localhost:5178"
HEARTBEAT_INTERVAL = 15  # seconds between keep-alive comments

# Shared secret for every state-changing request.  The server will not start
# without it, and with no token configured every such request is refused.
_INTERNAL_TOKEN: str = os.getenv("SSE_INTERNAL_TOKEN", "")

# Host headers accepted (blocks DNS-rebinding pages from reading local data)
ALLOWED_HOSTS: list[str] = [
    h.strip()
    for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_PROTECTED_GETS = {"/demo"}  # GETs that change what the dashboard shows


def _token_ok(token: str | None) -> bool:
    if not _INTERNAL_TOKEN or token is None:
        return False
    return hmac.compare_digest(token.encode(), _INTERNAL_TOKEN.encode())


async def _require_internal_token(
    x_internal_token: str | None = Header(default=None),
) -> None:
    """Dependency: validate X-Internal-Token header on POST publish endpoints."""
    if not _token_ok(x_internal_token):
        raise HTTPException(status_code=403, detail="Forbidden")


# ---------------------------------------------------------------------------
# In-memory broker: one asyncio.Queue per active SSE subscriber
# Each queue entry is a pre-formed SSE dict: {"data": "...", "event": "..."}
# (the "event" key is optional; omitting it produces an unnamed SSE event
#  which fires EventSource.onmessage — used for pipeline events to stay
#  backward-compatible with the existing frontend hook).
# ---------------------------------------------------------------------------

_queues: list[asyncio.Queue] = []
_latest_strategy_b_state: StrategyBState | None = None
# Replayed to new subscribers so a late-opened dashboard still sees risk alerts
_latest_gatekeeper_entry: dict | None = None


async def broadcast(payload: dict, event_type: str | None = None) -> None:
    entry: dict = {"data": json.dumps(payload)}
    if event_type:
        entry["event"] = event_type
    for q in list(_queues):
        if q.full():
            try:
                q.get_nowait()  # drop oldest to prevent slow-client memory leak
            except asyncio.QueueEmpty:
                pass
        await q.put(entry)
    log.info("broadcast[%s] → %d subscriber(s)", event_type or "message", len(_queues))


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


class PipelineEvent(BaseModel):
    stage: str
    status: str  # idle | running | done | error
    timestamp: str
    rows_processed: int = 0
    message: str = ""


class ScatterPointModel(BaseModel):
    z: float


class PairRowModel(BaseModel):
    long: str
    short: str
    z: float
    beta: float
    pnl: float


class StrategyAState(BaseModel):
    scatter: list[ScatterPointModel]
    pairs: list[PairRowModel]
    beta: float
    n_outliers: int
    n_symbols: int


class HoldingModel(BaseModel):
    tkr: str
    score: float
    wt: float
    pnl: float
    # 2-D expanded per-holding fields (all optional for backward compat)
    invested_rs: float | None = None
    current_value_rs: float | None = None
    qty: int | None = None
    avg_buy_price: float | None = None
    last_price: float | None = None
    kelly_f: float | None = None
    # Dividend metrics (from fundamentals table)
    div_yield_ttm: float | None = None
    div_growth_3y: float | None = None
    payout_ratio: float | None = None


class DividendRowModel(BaseModel):
    tkr: str
    ex: str  # formatted "12 Jun"
    amt: float  # estimated portfolio payout ₹
    status: str  # announced | up | paid


class StrategyBState(BaseModel):
    holdings: list[HoldingModel]
    dividends: list[DividendRowModel]
    capital: float
    # 2-D capital ledger fields (all optional for backward compat)
    seed_capital: float | None = None
    topups_total: float | None = None
    total_invested: float | None = None
    idle_cash: float | None = None
    unrealised_pnl: float | None = None
    realised_pnl: float | None = None
    dividend_income: float | None = None
    total_return_pct: float | None = None


class StrategyStatsModel(BaseModel):
    information_ratio: float
    max_drawdown_pct: float
    max_drawdown_days: int
    sharpe_30d: float
    alpha_vs_nifty_pct: float


class NavPointModel(BaseModel):
    date: str
    strat_a: float
    strat_b: float
    nifty: float


class TradeRecordModel(BaseModel):
    symbol: str
    strategy: str  # 'A' or 'B'
    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    days_held: int
    pnl_pct: float
    pnl_rs: float
    notional: float
    weight_pct: float
    entry_reason: str
    exit_reason: str


class BacktestState(BaseModel):
    strat_a: StrategyStatsModel
    strat_b: StrategyStatsModel
    nav: list[NavPointModel]
    trades: list[TradeRecordModel] = []
    start_date: str
    end_date: str
    n_days: int
    computed_at: str


class OvbFlagRow(BaseModel):
    symbol: str
    ovb: float
    beta_short: float
    beta_long: float
    regime: str
    window_end: str  # ISO date string "YYYY-MM-DD"
    sector: str | None = None
    is_negative_sector: bool = False


class GatekeeperRowModel(BaseModel):
    symbol: str
    vol_14d: float
    threshold: float
    kelly_f: float
    half_kelly: float
    is_blocked: bool
    reason: str = ""


class SectorConcentrationRow(BaseModel):
    sector: str
    pct: float
    breached: bool


class GatekeeperState(BaseModel):
    rows: list[GatekeeperRowModel]
    checked_at: str
    sector_concentration: list[SectorConcentrationRow] = []
    var_95_1d: float = 0.0
    auto_halt: bool = False
    auto_halt_reason: str = ""
    holdings_error: str = ""


class PairSignalModel(BaseModel):
    pair_id: str
    symbol_a: str
    symbol_b: str
    z_score: float
    signal: str  # LONG_A_SHORT_B | SHORT_A_LONG_B | EXIT | STOP | HOLD
    spread: float
    spread_mean: float
    spread_std: float
    z_history: list[float] = []  # last 30 rolling z-scores; empty when unavailable
    # Pair metadata from frozen config (replaces frontend PAIR_METADATA static map)
    half_life: float = 0.0
    oos_sharpe: float = 0.0
    is_psu: bool = False
    entry_z_threshold: float = 2.0
    exit_z_threshold: float = 0.5
    stop_z_threshold: float = 3.5


class PaperPositionModel(BaseModel):
    id: int
    pair_id: str
    side: str
    entry_date: str
    entry_z: float
    current_z: float
    unrealised_pnl: float
    status: str = "open"


class StrategyEState(BaseModel):
    signals: list[PairSignalModel]
    positions: list[PaperPositionModel]
    n_pairs: int
    n_active: int
    n_entered: int
    n_closed: int


class CoIntHealthResult(BaseModel):
    pair_id: str
    symbol_a: str
    symbol_b: str
    p_value: float
    is_healthy: bool
    checked_at: str


class CoIntHealthState(BaseModel):
    results: list[CoIntHealthResult]
    any_unhealthy: bool


class ConvictionItemModel(BaseModel):
    symbol: str
    votes: int
    tier: str
    voters: list[str]
    details: dict


class ConvictionState(BaseModel):
    conviction: list[ConvictionItemModel]
    total_scored: int


class TickerStatusState(BaseModel):
    status: str  # connected | reconnecting | disconnected | error
    message: str = ""
    timestamp: str = ""


class CapitalTopupRequest(BaseModel):
    amount: float
    notes: str = ""


# ---------------------------------------------------------------------------
# SSE generator
# ---------------------------------------------------------------------------


async def _event_generator(request: Request) -> AsyncGenerator[dict, None]:
    q: asyncio.Queue = asyncio.Queue(maxsize=500)
    if _latest_gatekeeper_entry is not None:
        q.put_nowait(_latest_gatekeeper_entry)
    _queues.append(q)
    log.info("SSE client connected  (total=%d)", len(_queues))
    try:
        while True:
            if await request.is_disconnected():
                break
            try:
                # Entries are already pre-formed {"data": ..., "event": ...} dicts
                entry = await asyncio.wait_for(q.get(), timeout=HEARTBEAT_INTERVAL)
                yield entry
            except asyncio.TimeoutError:
                yield {"comment": "heartbeat"}
    finally:
        _queues.remove(q)
        log.info("SSE client disconnected  (total=%d)", len(_queues))


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------


def _initialize_strategy_b_state_from_disk():
    global _latest_strategy_b_state
    import json
    from pathlib import Path

    path = Path("data/portfolios/holdings_b.json")
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                holdings = json.load(f)
            from execution.capital_ledger import get_summary

            summary = get_summary()
            seed_capital = summary.get("seed_capital", 25000.0)
            topups_total = summary.get("topups_total", 0.0)
            total_invested = summary.get("total_invested", seed_capital + topups_total)

            total_current_val = sum(h.get("current_value_rs", 0) for h in holdings)
            unrealised_pnl = sum(h.get("pnl", 0) for h in holdings)
            realised_pnl = summary.get("realised_pnl", 0.0)
            dividend_income = summary.get("dividend_income", 0.0)

            idle_cash = max(
                0.0, total_invested - sum(h.get("invested_rs", 0) for h in holdings)
            )
            total_value = total_current_val + idle_cash
            total_return_pct = (
                ((total_value / total_invested) - 1.0) * 100.0
                if total_invested > 0
                else 0.0
            )

            from strategy_b.engine import _load_dividends_for_symbols

            holding_symbols = {h.get("tkr") for h in holdings}
            div_events = _load_dividends_for_symbols(holding_symbols)

            model_dividends = []
            for d in div_events:
                model_dividends.append(
                    {
                        "tkr": d.symbol,
                        "ex": d.ex_label,
                        "amt": d.amount_per_share
                        * next(
                            (
                                h.get("qty", 0)
                                for h in holdings
                                if h.get("tkr") == d.symbol
                            ),
                            0,
                        ),
                        "status": d.status,
                    }
                )

            state_data = {
                "holdings": holdings,
                "dividends": model_dividends,
                "capital": total_value,
                "seed_capital": seed_capital,
                "topups_total": topups_total,
                "total_invested": total_invested,
                "idle_cash": idle_cash,
                "unrealised_pnl": unrealised_pnl,
                "realised_pnl": realised_pnl,
                "dividend_income": dividend_income,
                "total_return_pct": total_return_pct,
            }
            _latest_strategy_b_state = StrategyBState(**state_data)
            log.info("Initialized Strategy B state from holdings_b.json on startup")
        except Exception as e:
            log.warning("Failed to initialize Strategy B state from disk: %s", e)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not _INTERNAL_TOKEN:
        raise RuntimeError(
            "SSE_INTERNAL_TOKEN is empty. Set a long random value in backend/.env "
            '(python -c "import secrets; print(secrets.token_urlsafe(32))").'
        )
    workers = int(os.getenv("WEB_CONCURRENCY", "1"))
    if workers > 1:
        log.warning(
            "SSE server started with WEB_CONCURRENCY=%d. "
            "The in-process queue fan-out does NOT work across workers — "
            "subscribers on worker-N miss events posted to worker-M. "
            "Run with --workers 1 only.",
            workers,
        )

    # Initialize cached holdings B from disk
    _initialize_strategy_b_state_from_disk()

    # DB connection health-check — fail fast if DATABASE_URL is misconfigured
    try:
        from sqlalchemy import text
        from db.connection import get_engine

        _engine = get_engine()
        with _engine.connect() as _conn:
            _conn.execute(text("SELECT 1"))
        log.info("Lifespan: DB health-check passed.")
    except Exception as exc:
        log.error(
            "Lifespan: DB health-check FAILED — check DATABASE_URL in .env: %s", exc
        )
        raise RuntimeError(f"Database unavailable at startup: {exc}") from exc

    # Start background scheduler
    try:
        import scheduler

        scheduler.start_scheduler()
        log.info("Lifespan: Background scheduler started.")
    except Exception as exc:
        log.error("Lifespan: Failed to start background scheduler: %s", exc)

    log.info("ResidualEdge SSE server ready on port 8765 (workers=%d)", workers)
    yield

    # Stop background scheduler
    try:
        import scheduler

        scheduler.stop_scheduler()
        log.info("Lifespan: Background scheduler stopped.")
    except Exception as exc:
        log.error("Lifespan: Failed to stop background scheduler: %s", exc)


app = FastAPI(title="ResidualEdge SSE Server", lifespan=lifespan)
app.include_router(portfolio_router)


@app.middleware("http")
async def _guard_state_changes(request: Request, call_next):
    """Require the token on every state-changing request, including new routes."""
    if request.method not in _SAFE_METHODS or request.url.path in _PROTECTED_GETS:
        if not _token_ok(request.headers.get("x-internal-token")):
            return JSONResponse({"detail": "Forbidden"}, status_code=403)
    return await call_next(request)


# Added after the guard so CORS wraps it and 403s stay readable by the browser
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class HaltRequest(BaseModel):
    armed: bool
    reason: str = "Manual kill switch"


@app.get("/halt")
async def get_halt():
    return halt.status()


@app.post("/halt")
async def set_halt(req: HaltRequest):
    if req.armed:
        halt.arm(req.reason)
    else:
        halt.clear()
    return halt.status()


@app.get("/events")
async def events(request: Request):
    return EventSourceResponse(_event_generator(request))


@app.post("/publish", dependencies=[Depends(_require_internal_token)])
async def publish(event: PipelineEvent):
    # Unnamed SSE event → fires EventSource.onmessage in the frontend
    await broadcast(event.model_dump())
    return {"ok": True, "subscribers": len(_queues)}


@app.post("/publish/strategy_a", dependencies=[Depends(_require_internal_token)])
async def publish_strategy_a(state: StrategyAState):
    # Named SSE event "strategy_a" → frontend listens via addEventListener
    await broadcast(state.model_dump(), event_type="strategy_a")
    return {"ok": True, "subscribers": len(_queues)}


@app.post("/publish/strategy_b", dependencies=[Depends(_require_internal_token)])
async def publish_strategy_b(state: StrategyBState):
    global _latest_strategy_b_state
    _latest_strategy_b_state = state
    # Named SSE event "strategy_b" → frontend listens via addEventListener
    await broadcast(state.model_dump(), event_type="strategy_b")
    return {"ok": True, "subscribers": len(_queues)}


@app.get("/api/strategy_b/holdings", response_model=StrategyBState)
async def get_strategy_b_holdings_api():
    global _latest_strategy_b_state
    if _latest_strategy_b_state is None:
        return {"holdings": [], "dividends": [], "capital": 0.0}
    return _latest_strategy_b_state


@app.get("/api/scheduler/status")
async def get_scheduler_status():
    """Return scheduler status, job times, and last 10 log lines."""
    try:
        import scheduler

        return scheduler.get_status()
    except Exception as exc:
        log.error("GET /api/scheduler/status failed: %s", exc)
        return {"status": "error", "message": str(exc), "jobs": [], "logs": []}


@app.post("/publish/backtest", dependencies=[Depends(_require_internal_token)])
async def publish_backtest(state: BacktestState):
    # Named SSE event "backtest" → frontend listens via addEventListener
    await broadcast(state.model_dump(), event_type="backtest")
    return {"ok": True, "subscribers": len(_queues)}


@app.post("/publish/gatekeeper", dependencies=[Depends(_require_internal_token)])
async def publish_gatekeeper(state: GatekeeperState):
    # Named SSE event "gatekeeper" → frontend updates RiskGatekeeper panel
    global _latest_gatekeeper_entry
    payload = state.model_dump()
    _latest_gatekeeper_entry = {"data": json.dumps(payload), "event": "gatekeeper"}
    await broadcast(payload, event_type="gatekeeper")
    return {"ok": True, "subscribers": len(_queues)}


@app.post("/publish/strategy_e", dependencies=[Depends(_require_internal_token)])
async def publish_strategy_e(state: StrategyEState):
    await broadcast(state.model_dump(), event_type="strategy_e")
    return {"ok": True, "subscribers": len(_queues)}


@app.post("/publish/coint_health", dependencies=[Depends(_require_internal_token)])
async def publish_coint_health(state: CoIntHealthState):
    await broadcast(state.model_dump(), event_type="coint_health")
    return {"ok": True, "subscribers": len(_queues)}


@app.post("/publish/conviction", dependencies=[Depends(_require_internal_token)])
async def publish_conviction(state: ConvictionState):
    await broadcast(state.model_dump(), event_type="conviction")
    return {"ok": True, "subscribers": len(_queues)}


@app.post("/publish/ticker_status", dependencies=[Depends(_require_internal_token)])
async def publish_ticker_status(state: TickerStatusState):
    """KiteTicker WebSocket connection state — connected/reconnecting/disconnected/error."""
    await broadcast(state.model_dump(), event_type="ticker_status")
    return {"ok": True, "subscribers": len(_queues)}


@app.get("/conviction/latest", response_model=ConvictionState)
async def conviction_latest():
    """Return the most recent conviction candidates. Returns empty list if unavailable."""
    try:
        import json
        from pathlib import Path

        path = Path("data/signals/conviction_latest.json")
        if not path.exists():
            return {"conviction": [], "total_scored": 0}
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Filter top-10 high/medium
        top_10 = [r for r in data if r.get("tier") == "HIGH"][:10]
        if len(top_10) < 10:
            mediums = [r for r in data if r.get("tier") == "MEDIUM"]
            top_10.extend(mediums[: 10 - len(top_10)])
        return {"conviction": top_10, "total_scored": len(data)}
    except Exception as exc:
        log.warning("conviction_latest failed: %s", exc)
        return {"conviction": [], "total_scored": 0}


@app.get("/strategy_e/positions", response_model=list[PaperPositionModel])
async def strategy_e_positions():
    """Return current open Strategy E paper positions. Returns [] if DB unavailable."""
    try:
        from strategy_e.paper_tracker import get_open_positions

        return [PaperPositionModel(**p) for p in get_open_positions()]
    except Exception as exc:
        log.warning("strategy_e_positions: %s — returning []", exc)
        return []


@app.get("/api/strategy_e/latest", response_model=StrategyEState)
async def get_strategy_e_latest():
    """Return the most recent Strategy E state."""
    try:
        import json
        from pathlib import Path
        from strategy_e.paper_tracker import get_open_positions
        from strategy_e.cointegration import load_pairs_from_config

        signals = []
        sig_path = Path("data/signals/strategy_e_latest.json")
        if sig_path.exists():
            with open(sig_path, "r", encoding="utf-8") as f:
                signals = json.load(f)

        positions = get_open_positions()
        pairs = load_pairs_from_config()

        return {
            "signals": signals,
            "positions": positions,
            "n_pairs": len(pairs),
            "n_active": len(positions),
            "n_entered": 0,
            "n_closed": 0,
        }
    except Exception as exc:
        log.warning("strategy_e_latest failed: %s", exc)
        return {
            "signals": [],
            "positions": [],
            "n_pairs": 0,
            "n_active": 0,
            "n_entered": 0,
            "n_closed": 0,
        }


@app.get("/api/coint_health/latest", response_model=CoIntHealthState)
async def get_coint_health_latest():
    """Return the weekly cointegration health results."""
    try:
        import json
        from pathlib import Path

        path = Path("data/signals/coint_health_latest.json")
        if not path.exists():
            return {"results": [], "any_unhealthy": False}

        with open(path, "r", encoding="utf-8") as f:
            results = json.load(f)

        mapped_results = []
        any_unhealthy = False
        for r in results:
            pair_id = r.get("pair_id", "")
            parts = pair_id.split("/")
            if len(parts) != 2:
                parts = pair_id.split("_")
            symbol_a = parts[0] if len(parts) > 0 else ""
            symbol_b = parts[1] if len(parts) > 1 else ""

            p_val = r.get("p_value", 0.0)
            is_h = r.get("is_healthy", True)
            if p_val > 0.10:
                is_h = False
            if not is_h:
                any_unhealthy = True

            mapped_results.append(
                {
                    "pair_id": pair_id,
                    "symbol_a": symbol_a,
                    "symbol_b": symbol_b,
                    "p_value": p_val,
                    "is_healthy": is_h,
                    "checked_at": r.get("checked_at", ""),
                }
            )

        return {"results": mapped_results, "any_unhealthy": any_unhealthy}
    except Exception as exc:
        log.warning("coint_health_latest failed: %s", exc)
        return {"results": [], "any_unhealthy": False}


@app.post("/capital/topup", dependencies=[Depends(_require_internal_token)])
async def capital_topup(req: CapitalTopupRequest):
    """Record a capital top-up event to the DB and broadcast updated ledger via SSE."""
    if req.amount <= 0:
        raise HTTPException(status_code=422, detail="amount must be positive")
    try:
        from execution.capital_ledger import record_event

        row_id = record_event("topup", req.amount, req.notes)
        log.info("Capital top-up recorded: ₹%.2f  (id=%d)", req.amount, row_id)
        return {"ok": True, "id": row_id, "amount": req.amount}
    except Exception as exc:
        log.error("capital_topup failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/macro/regime")
async def macro_regime():
    """Return the computed macro sector regime signals."""
    try:
        from macro.sector_scores import load_sector_regime

        regime = load_sector_regime()
        if regime is None:
            return {"last_updated": "", "is_stale": True, "sectors": {}}
        return regime
    except Exception as exc:
        log.warning("macro_regime failed: %s", exc)
        return {"last_updated": "", "is_stale": True, "sectors": {}}


@app.get("/macro/market_context")
async def macro_market_context():
    """Return FII/DII net flows, USD/INR, and Brent crude from DB or JSON cache.

    All three are optional — returns null values if data not yet ingested.
    FII/DII: last 5 trading days net institutional flow (₹ Cr)
    USD/INR: last close from adjusted_prices where symbol='USDINR'
    Brent: last close from adjusted_prices where symbol='BRENTOIL'
    """
    result: dict = {
        "fii_net_5d": None,  # ₹ Cr net FII over last 5 days
        "dii_net_5d": None,  # ₹ Cr net DII over last 5 days
        "fii_flow_series": [],  # list of {date, net_cr} for last 5 days
        "usdinr": None,
        "usdinr_change_pct": None,
        "brent_usd": None,
        "brent_change_pct": None,
    }
    try:
        from sqlalchemy import text as _text
        from db.connection import get_engine

        engine = get_engine()
        with engine.connect() as conn:
            # USD/INR
            row = conn.execute(
                _text("""
                SELECT close, prev_close FROM adjusted_prices
                WHERE symbol = 'USDINR' ORDER BY date DESC LIMIT 1
            """)
            ).fetchone()
            if row:
                result["usdinr"] = round(float(row[0]), 4)
                if row[1]:
                    result["usdinr_change_pct"] = round(
                        (float(row[0]) - float(row[1])) / float(row[1]) * 100, 3
                    )

            # Brent crude
            row2 = conn.execute(
                _text("""
                SELECT close, prev_close FROM adjusted_prices
                WHERE symbol = 'BRENTOIL' ORDER BY date DESC LIMIT 1
            """)
            ).fetchone()
            if row2:
                result["brent_usd"] = round(float(row2[0]), 2)
                if row2[1]:
                    result["brent_change_pct"] = round(
                        (float(row2[0]) - float(row2[1])) / float(row2[1]) * 100, 2
                    )
    except Exception as exc:
        log.debug("macro_market_context DB query skipped: %s", exc)

    # FII/DII: try JSON cache written by macro_fetcher ingestion job
    try:
        from pathlib import Path as _P

        fii_path = _P("data/macro/fii_dii_latest.json")
        if fii_path.exists():
            import json as _json

            flows = _json.loads(fii_path.read_text(encoding="utf-8"))
            if isinstance(flows, list) and flows:
                result["fii_flow_series"] = flows[-5:]
                result["fii_net_5d"] = round(
                    sum(f.get("fii_net_cr", 0) for f in flows[-5:]), 0
                )
                result["dii_net_5d"] = round(
                    sum(f.get("dii_net_cr", 0) for f in flows[-5:]), 0
                )
    except Exception as exc:
        log.debug("macro_market_context FII/DII load skipped: %s", exc)

    return result


@app.get("/ovb/latest", response_model=list[OvbFlagRow])
async def ovb_latest():
    """Return the most recent flagged OVB row per symbol, sorted by |OVB| descending.
    Returns [] if the DB is unavailable or no scan has run yet.
    """
    try:
        from sqlalchemy import func, select
        from db.connection import get_engine
        from db.models import ovb_results as ovb_table
        from db.models import equities

        engine = get_engine()
        with engine.connect() as conn:
            # Subquery: latest window_end per flagged symbol
            sub = (
                select(
                    ovb_table.c.symbol,
                    func.max(ovb_table.c.window_end).label("max_end"),
                )
                .where(ovb_table.c.flagged == True)  # noqa: E712
                .group_by(ovb_table.c.symbol)
                .subquery()
            )
            stmt = (
                select(
                    ovb_table.c.symbol,
                    ovb_table.c.ovb,
                    ovb_table.c.beta_short,
                    ovb_table.c.beta_long,
                    ovb_table.c.regime,
                    ovb_table.c.window_end,
                    equities.c.sector,
                )
                .join(
                    sub,
                    (ovb_table.c.symbol == sub.c.symbol)
                    & (ovb_table.c.window_end == sub.c.max_end),
                )
                .join(
                    equities,
                    ovb_table.c.symbol == equities.c.symbol,
                    isouter=True,
                )
                .where(ovb_table.c.flagged == True)  # noqa: E712
                .order_by(func.abs(ovb_table.c.ovb).desc())
            )
            rows = conn.execute(stmt).fetchall()

        from macro.sector_scores import load_sector_regime

        regime_data = load_sector_regime()
        negative_sectors = set()
        if regime_data and "sectors" in regime_data:
            negative_sectors = {
                sec
                for sec, info in regime_data["sectors"].items()
                if info.get("label") == "NEGATIVE"
            }

        return [
            OvbFlagRow(
                symbol=r.symbol,
                ovb=round(float(r.ovb), 4),
                beta_short=round(float(r.beta_short), 4),
                beta_long=round(float(r.beta_long), 4),
                regime=r.regime,
                window_end=str(r.window_end),
                sector=r.sector,
                is_negative_sector=(r.sector in negative_sectors)
                if r.sector
                else False,
            )
            for r in rows
        ]
    except Exception as exc:
        log.warning(
            "ovb_latest: DB unavailable or query failed (%s) — returning []", exc
        )
        return []


@app.get("/api/strategy_e/fm_gate")
async def get_fm_gate_result():
    """Return Priority-11 gate result (PASS/FAIL + per-variant Sharpes)."""
    try:
        import csv as _csv
        from pathlib import Path as _P

        path = _P("research/fm_gate_results.csv")
        if not path.exists():
            return {
                "gate_passed": False,
                "message": "Gate not run yet — execute fm_backtest_gate.py",
            }

        result: dict = {"gate_passed": False}
        with open(path, "r", newline="", encoding="utf-8") as f:
            for row in _csv.reader(f):
                if len(row) == 2:
                    k, v = row[0].strip(), row[1].strip()
                    if k == "gate_result":
                        result["gate_passed"] = v == "PASS"
                        result["gate_result"] = v
                    elif k in (
                        "run_date",
                        "v0_agg_sharpe",
                        "v4_agg_sharpe",
                        "gate_margin",
                        "v1_backend",
                        "v2_backend",
                        "v3_backend",
                    ):
                        result[k] = v
        return result
    except Exception as exc:
        log.error("GET /api/strategy_e/fm_gate failed: %s", exc)
        return {"gate_passed": False, "message": str(exc)}


@app.get("/api/strategy_e/fm_overlays")
async def get_fm_overlays():
    """Return cached FM forecast overlays for all Strategy E pairs."""
    try:
        from pathlib import Path as _P

        path = _P("research/fm_forecasts.json")
        if not path.exists():
            return {"gate_passed": False, "pairs": {}}
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        log.error("GET /api/strategy_e/fm_overlays failed: %s", exc)
        return {"gate_passed": False, "pairs": {}}


@app.get("/api/strategy_e/history")
async def get_strategy_e_history():
    """Return closed Strategy E paper position history from outcomes JSON.

    Each record: pair_id, entry_date, exit_date, entry_z, exit_z,
                 pnl_pct (fraction, e.g. 0.0035 = +0.35%), exit_reason.
    """
    try:
        from pathlib import Path as _P

        path = _P("data/signals/strategy_e_outcomes.json")
        if not path.exists():
            return {"history": [], "n_closed": 0, "win_rate": None}
        outcomes: list[dict] = json.loads(path.read_text(encoding="utf-8"))
        n_closed = len(outcomes)
        n_wins = sum(1 for o in outcomes if o.get("pnl_pct", 0) > 0)
        win_rate = round(n_wins / n_closed * 100, 1) if n_closed > 0 else None
        return {"history": outcomes, "n_closed": n_closed, "win_rate": win_rate}
    except Exception as exc:
        log.error("GET /api/strategy_e/history failed: %s", exc)
        return {"history": [], "n_closed": 0, "win_rate": None}


@app.get("/api/universe")
async def get_universe(sector: str = "", search: str = ""):
    """
    Return all equities joined with their latest fundamentals.
    Optional query params: sector (exact match), search (symbol/name substring).
    """
    try:
        from sqlalchemy import func, select

        from db.connection import get_engine
        from db.models import equities, fundamentals

        engine = get_engine()
        with engine.connect() as conn:
            latest_date = (
                select(
                    fundamentals.c.symbol,
                    func.max(fundamentals.c.trade_date).label("max_date"),
                )
                .group_by(fundamentals.c.symbol)
                .subquery()
            )
            latest_fund = (
                select(fundamentals)
                .join(
                    latest_date,
                    (fundamentals.c.symbol == latest_date.c.symbol)
                    & (fundamentals.c.trade_date == latest_date.c.max_date),
                )
                .subquery()
            )
            q = select(
                equities.c.symbol,
                equities.c.name,
                equities.c.sector,
                equities.c.industry,
                equities.c.is_active,
                equities.c.isin,
                latest_fund.c.pe_ratio,
                latest_fund.c.price_to_book,
                latest_fund.c.roe,
                latest_fund.c.de_ratio,
                latest_fund.c.net_margin,
                latest_fund.c.ebitda_margin,
                latest_fund.c.dividend_yield,
                latest_fund.c.fcf_yield,
                latest_fund.c.revenue_growth,
                latest_fund.c.eps_growth_5y,
                latest_fund.c.promoter_pct,
                latest_fund.c.market_cap,
                latest_fund.c.beta_1y,
                latest_fund.c.week52_high,
                latest_fund.c.week52_low,
                latest_fund.c.trade_date.label("fundamentals_date"),
            ).outerjoin(latest_fund, equities.c.symbol == latest_fund.c.symbol)

            if sector:
                q = q.where(
                    (equities.c.sector == sector) | (equities.c.industry == sector)
                )

            rows = conn.execute(q).fetchall()

        def _f(v: object) -> float | None:
            return float(v) if v is not None else None

        stocks = []
        for r in rows:
            sym = r.symbol
            if (
                search
                and search.lower() not in sym.lower()
                and search.lower() not in (r.name or "").lower()
            ):
                continue
            stocks.append(
                {
                    "symbol": sym,
                    "name": r.name or "",
                    "sector": r.sector or "",
                    "industry": r.industry or "",
                    "is_active": bool(r.is_active),
                    "isin": r.isin or "",
                    "pe_ratio": _f(r.pe_ratio),
                    "price_to_book": _f(r.price_to_book),
                    "roe": _f(r.roe),
                    "de_ratio": _f(r.de_ratio),
                    "net_margin": _f(r.net_margin),
                    "ebitda_margin": _f(r.ebitda_margin),
                    "dividend_yield": _f(r.dividend_yield),
                    "fcf_yield": _f(r.fcf_yield),
                    "revenue_growth": _f(r.revenue_growth),
                    "eps_growth_5y": _f(r.eps_growth_5y),
                    "promoter_pct": _f(r.promoter_pct),
                    "market_cap": _f(r.market_cap),
                    "beta_1y": _f(r.beta_1y),
                    "week52_high": _f(r.week52_high),
                    "week52_low": _f(r.week52_low),
                    "fundamentals_date": str(r.fundamentals_date)
                    if r.fundamentals_date
                    else None,
                }
            )

        stocks.sort(key=lambda s: (not s["is_active"], -(s["market_cap"] or 0)))
        return {"count": len(stocks), "stocks": stocks}

    except Exception as exc:
        log.error("GET /api/universe failed: %s", exc)
        return {"count": 0, "stocks": [], "error": str(exc)}


@app.get("/health")
async def health():
    return {
        "ok": True,
        "subscribers": len(_queues),
        "ts": datetime.utcnow().isoformat() + "Z",
    }


class RatingRequest(BaseModel):
    rating: str  # useful | noise | wrong | unrated


@app.get("/research/briefs")
async def get_all_briefs():
    """Return latest brief for all symbols in the universe."""
    try:
        from research.db import get_all_latest_briefs

        return get_all_latest_briefs()
    except Exception as exc:
        log.error("GET /research/briefs failed: %s", exc)
        return []


@app.get("/research/briefs/{symbol}")
async def get_brief_details(symbol: str):
    """Return latest brief + history for the specified symbol."""
    try:
        from research.db import get_latest_brief, get_brief_history

        latest = get_latest_brief(symbol.upper())
        history = get_brief_history(symbol.upper(), n_days=30)
        return {"latest": latest, "history": history}
    except Exception as exc:
        log.error("GET /research/briefs/%s failed: %s", symbol, exc)
        return {"latest": None, "history": []}


@app.post("/research/regenerate/{symbol}")
async def regenerate_brief(symbol: str):
    """Triggers research generation manually for the specified symbol."""
    try:
        from research.run_daily_brief import run_research_pipeline

        # Run synchronously in the background threadpool so we don't block event loop
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, run_research_pipeline, symbol.upper())
        return {"ok": True, "result": result}
    except Exception as exc:
        log.error("Failed to regenerate brief for %s: %s", symbol, exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/research/rate/{symbol}/{brief_date}")
async def rate_brief(symbol: str, brief_date: str, req: RatingRequest):
    """Sets human_rating for a brief (Quality Tracking)."""
    if req.rating not in ("useful", "noise", "wrong", "unrated"):
        raise HTTPException(status_code=422, detail="Invalid rating")
    try:
        from sqlalchemy import update
        from db.connection import get_engine
        from db.models import research_briefs

        # Parse date
        dt = datetime.strptime(brief_date, "%Y-%m-%d").date()
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(
                update(research_briefs)
                .where(research_briefs.c.symbol == symbol.upper())
                .where(research_briefs.c.brief_date == dt)
                .values(human_rating=req.rating)
            )
        return {"ok": True}
    except Exception as exc:
        log.error("Failed to rate brief for %s: %s", symbol, exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/market/nifty")
async def get_nifty_level():
    """Return Nifty 50 last close and day change % from adjusted_prices table.

    Falls back to the most recent entry if today's data isn't yet available.
    Returns: {level: float, change_pct: float, date: str} or null fields on error.
    """
    try:
        from sqlalchemy import text
        from db.connection import get_engine

        engine = get_engine()
        with engine.connect() as conn:
            row = conn.execute(
                text("""
                SELECT date, close, prev_close
                FROM adjusted_prices
                WHERE symbol = 'NIFTY50'
                ORDER BY date DESC
                LIMIT 1
            """)
            ).fetchone()
            if row:
                close = float(row[1])
                prev = float(row[2]) if row[2] else close
                return {
                    "level": round(close, 2),
                    "change_pct": round((close - prev) / prev * 100, 2)
                    if prev
                    else 0.0,
                    "date": str(row[0]),
                }
    except Exception:
        pass
    # Fallback: return null values — UI shows '—'
    return {"level": None, "change_pct": None, "date": None}


@app.get("/research/calibration")
async def get_research_calibration():
    """
    Return directional accuracy for 5d, 30d, and 90d lookback windows (ACTION-029).
    Each window reports how often 'weakening'/'broken' calls preceded a price decline.
    """
    try:
        from research.db import get_calibration_windows

        return get_calibration_windows()
    except Exception as exc:
        log.error("GET /research/calibration failed: %s", exc)
        null_window = {
            "total": 0,
            "correct": 0,
            "accuracy_pct": None,
            "min_threshold": 55.0,
            "sufficient_data": False,
        }
        return {"d5": null_window, "d30": null_window, "d90": null_window}


@app.get("/strategy_a/correlation")
async def strategy_a_correlation(symbols: str = ""):
    """
    Return pairwise return correlation matrix for Strategy A pair leg symbols (ACTION-023).
    symbols: comma-separated list e.g. INFY,HDFCBANK,SBIN
    """
    try:
        from sqlalchemy import select, and_
        from db.connection import get_engine
        from db.models import adjusted_prices as ap_table
        from datetime import date, timedelta
        import numpy as np

        sym_list = [s.strip().upper() for s in symbols.split(",") if s.strip()][:8]
        if not sym_list:
            return {"symbols": [], "matrix": [], "n_days": 0}

        engine = get_engine()
        end_date = date.today()
        start_date = end_date - timedelta(days=110)  # ~63+ trading days buffer

        returns: dict[str, list[float]] = {}
        with engine.connect() as conn:
            for sym in sym_list:
                rows = conn.execute(
                    select(ap_table.c.close_adj)
                    .where(
                        and_(
                            ap_table.c.symbol == sym,
                            ap_table.c.trade_date >= start_date,
                            ap_table.c.trade_date <= end_date,
                            ap_table.c.close_adj > 0,
                        )
                    )
                    .order_by(ap_table.c.trade_date.asc())
                ).fetchall()
                prices = [float(r.close_adj) for r in rows]
                if len(prices) >= 5:
                    returns[sym] = [
                        prices[i] / prices[i - 1] - 1 for i in range(1, len(prices))
                    ]
                else:
                    returns[sym] = []

        valid = [s for s in sym_list if len(returns[s]) >= 5]
        if not valid:
            n = len(sym_list)
            matrix = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
            return {"symbols": sym_list, "matrix": matrix, "n_days": 0}

        min_len = min(len(returns[s]) for s in valid)
        min_len = min(min_len, 63)
        arr = np.array([returns[s][-min_len:] for s in valid])
        corr = np.corrcoef(arr)

        return {
            "symbols": valid,
            "matrix": [
                [round(float(corr[i][j]), 3) for j in range(len(valid))]
                for i in range(len(valid))
            ],
            "n_days": min_len,
        }
    except Exception as exc:
        log.error("GET /strategy_a/correlation failed: %s", exc)
        return {"symbols": [], "matrix": [], "n_days": 0}


@app.get("/strategy_c/analytics")
async def strategy_c_analytics():
    """Return trade-level analytics for Strategy C charts.

    Reads data/strategy_c/trade_analytics.json written by the backtest engine.
    Returns null fields when the file doesn't exist (sweep not yet run).

    Expected file schema:
      hourly_win_rates: {hour_str: win_rate_0_to_1}  e.g. {"9": 0.54, "10": 0.48}
      monthly_win_rates: {YYYY-MM: win_rate}         e.g. {"2024-01": 0.55}
      daily_pnl: {YYYY-MM-DD: net_pnl_rs}            e.g. {"2024-01-15": 1250.0}
      best_signal: str
    """
    try:
        from pathlib import Path as _P

        path = _P("data/strategy_c/trade_analytics.json")
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as exc:
        log.warning("strategy_c_analytics failed: %s", exc)
    return {
        "hourly_win_rates": None,
        "monthly_win_rates": None,
        "daily_pnl": None,
        "best_signal": None,
        "message": "Run a backtest sweep to generate trade analytics data",
    }


@app.get("/strategy_c/latest")
async def strategy_c_latest():
    """Return the latest parameter sweep results for Strategy C."""
    try:
        from pathlib import Path

        path = Path("data/signals/strategy_c_latest.json")
        if not path.exists():
            # Seed a default structure if not run yet
            return {
                "best_config": {
                    "entry_signal": "vwap_pullback",
                    "max_sim": 3,
                    "max_trades_per_day": 5,
                    "stop_atr_mult": 1.5,
                    "target_atr_mult": 2.5,
                    "daily_profit_lock_pct": 0.02,
                    "daily_loss_cap_pct": 0.015,
                    "train_win_days_pct": 0.0,
                    "test_win_days_pct": 0.0,
                    "train_test_gap": 0.0,
                    "net_pnl": 0.0,
                    "total_trades": 0,
                    "cost_drag_pct": 0.0,
                    "robustness_label": "Unstable — do not trust",
                    "mc_lower_win_days": 0.0,
                    "mc_upper_win_days": 0.0,
                    "null_rate": 0.0,
                },
                "trials_count": 0,
                "robustness_results": [],
            }
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        log.warning("strategy_c_latest failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/strategy_c/trials")
async def strategy_c_trials():
    """Return all trials raw results from the companion CSV file."""
    try:
        from pathlib import Path
        import pandas as pd

        path = Path("data/strategy_c/jarvis_100perday_raw.csv")
        if not path.exists():
            return []
        df = pd.read_csv(path)
        return df.to_dict(orient="records")
    except Exception as exc:
        log.error("GET /strategy_c/trials failed: %s", exc)
        return []


@app.get("/strategy_c/download/report")
async def strategy_c_download_report():
    """Download the detailed 6-sheet Excel parameter search report."""
    from pathlib import Path
    from fastapi.responses import FileResponse

    path = Path("data/strategy_c/jarvis_optuna_report.xlsx")
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Excel report not found. Run the backtest sweep first.",
        )
    return FileResponse(
        path,
        filename="jarvis_optuna_report.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/strategy_c/download/raw")
async def strategy_c_download_raw():
    """Download the raw trials CSV file."""
    from pathlib import Path
    from fastapi.responses import FileResponse

    path = Path("data/strategy_c/jarvis_100perday_raw.csv")
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Raw CSV file not found. Run the backtest sweep first.",
        )
    return FileResponse(
        path, filename="jarvis_100perday_raw.csv", media_type="text/csv"
    )


@app.post("/strategy_c/run")
async def strategy_c_run():
    """Triggers the full Strategy C (JARVIS) backtester pipeline runner in a background thread."""
    try:
        from strategy_c.pipeline import run_strategy_c_pipeline

        loop = asyncio.get_event_loop()
        # Dispatch to threadpool so we don't block SSE server
        asyncio.create_task(loop.run_in_executor(None, run_strategy_c_pipeline))
        return {"ok": True}
    except Exception as exc:
        log.error("Failed to start Strategy C pipeline: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/brahma/stocks")
@app.get("/api/v1/stocks")
async def get_brahma_stocks():
    """Return the latest scored stock leaderboard for Brahma-AI (ACTION-020)."""
    try:
        from pathlib import Path
        import config as _cfg

        tg_ok = bool(
            getattr(_cfg, "TELEGRAM_BOT_TOKEN", "")
            and getattr(_cfg, "TELEGRAM_CHAT_ID", "")
        )
        path = Path("data/signals/brahma_latest.json")
        if not path.exists():
            return {"last_updated": "", "leaderboard": [], "telegram_configured": tg_ok}
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("telegram_configured", tg_ok)
        return data
    except Exception as exc:
        log.error("Failed to load brahma stocks: %s", exc)
        return {"last_updated": "", "leaderboard": []}


@app.get("/brahma/stocks/{symbol}/filings")
@app.get("/api/v1/stocks/{symbol}/filings")
async def get_brahma_stock_filings(symbol: str):
    """Return all historical extractions/filings for a specific symbol."""
    try:
        from sqlalchemy import select
        from db.connection import get_engine
        from db.models import brahma_extractions

        engine = get_engine()
        with engine.connect() as conn:
            stmt = (
                select(brahma_extractions)
                .where(brahma_extractions.c.symbol == symbol.upper())
                .order_by(brahma_extractions.c.filing_date.desc())
            )
            rows = conn.execute(stmt).fetchall()

        return [
            {
                "id": r.id,
                "symbol": r.symbol,
                "filing_date": str(r.filing_date),
                "filing_name": r.filing_name,
                "datacenter_exposure": bool(r.datacenter_exposure),
                "capacity_mw_announced": int(r.capacity_mw_announced or 0),
                "order_book_cr": float(r.order_book_cr or 0.0),
                "bottleneck_category": r.bottleneck_category or "None",
                "confidence_score": float(r.confidence_score or 0.0),
                "infrastructure_score": float(r.infrastructure_score or 0.0),
                "hype_risk": bool(r.hype_risk),
                "text_evidence": r.text_evidence or "",
                "extracted_at": r.extracted_at.isoformat() if r.extracted_at else None,
            }
            for r in rows
        ]
    except Exception as exc:
        log.error("Failed to fetch filings for %s: %s", symbol, exc)
        return []


@app.post("/brahma/run")
async def run_brahma():
    """Triggers the full Brahma-AI pipeline in a background thread."""
    try:
        from strategy_d.pipeline import run_brahma_pipeline

        loop = asyncio.get_event_loop()
        # Dispatch to threadpool so we don't block SSE server
        asyncio.create_task(loop.run_in_executor(None, run_brahma_pipeline))
        return {
            "ok": True,
            "message": "Brahma-AI pipeline run dispatched to background task.",
        }
    except Exception as exc:
        log.error("Failed to start Brahma-AI pipeline: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


# ---------------------------------------------------------------------------
# Demo: fake pipeline run for frontend testing
# ---------------------------------------------------------------------------

_DEMO_STAGES = [
    ("Data Ingestion", "running", 0, ""),
    ("Data Ingestion", "done", 2_418_902, ""),
    ("Survivorship / CA Normalizer", "running", 0, ""),
    ("Survivorship / CA Normalizer", "done", 1_902_144, ""),
    ("Log-Transform", "running", 0, ""),
    ("Log-Transform", "done", 1_902_144, ""),
    ("OVB Scanner", "running", 0, ""),
    ("OVB Scanner", "done", 382_000, "residual outliers=7"),
    ("Backtest Engine", "running", 0, ""),
    ("Backtest Engine", "done", 4_200_000, "IR=0.82 maxDD=12.4%"),
    ("Order Router", "running", 0, ""),
    ("Order Router", "done", 0, "routing active"),
]


async def _run_demo() -> None:
    log.info("Demo pipeline sequence started")
    for stage, status, rows, msg in _DEMO_STAGES:
        ts = datetime.now().strftime("%H:%M:%S")
        # Unnamed event → onmessage fires (pipeline monitor)
        await broadcast(
            PipelineEvent(
                stage=stage,
                status=status,
                timestamp=ts,
                rows_processed=rows,
                message=msg,
            ).model_dump()
        )
        await asyncio.sleep(2.0)
    log.info("Demo pipeline sequence complete")


@app.get("/demo")
async def demo(request: Request) -> dict[str, str]:
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1"):
        raise HTTPException(status_code=403, detail="/demo is restricted to localhost")
    asyncio.create_task(_run_demo())
    return {"ok": "true", "message": "Demo pipeline sequence started — watch /events"}
