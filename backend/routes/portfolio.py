import io
import csv
import json
import logging
from pathlib import Path
from datetime import date
from fastapi import APIRouter, File, UploadFile, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)

HOLDINGS_PATH = Path("data/portfolios/holdings_b.json")


class HoldingImportItem(BaseModel):
    symbol: str
    quantity: int
    avg_buy_price: float
    buy_date: str


class CommitRequest(BaseModel):
    holdings: list[HoldingImportItem]


def compute_holdings_metrics(imported_items: list[HoldingImportItem]) -> list[dict]:
    # 1. Load latest signals from data/signals/strategy_b_latest.json
    signals = {}
    sig_path = Path("data/signals/strategy_b_latest.json")
    if sig_path.exists():
        try:
            with open(sig_path, "r", encoding="utf-8") as f:
                signals = json.load(f)
        except Exception as e:
            log.warning("Failed to load strategy_b_latest.json: %s", e)

    # 2. Get last close prices from database for missing symbols
    db_prices = {}
    missing_symbols = [
        item.symbol.upper()
        for item in imported_items
        if item.symbol.upper() not in signals
    ]
    if missing_symbols:
        try:
            from db.connection import get_engine
            from sqlalchemy import select
            from db.models import adjusted_prices

            engine = get_engine()
            with engine.connect() as conn:
                for sym in missing_symbols:
                    stmt = (
                        select(adjusted_prices.c.close_adj)
                        .where(adjusted_prices.c.symbol == sym)
                        .order_by(adjusted_prices.c.trade_date.desc())
                        .limit(1)
                    )
                    row = conn.execute(stmt).fetchone()
                    if row and row.close_adj:
                        db_prices[sym] = float(row.close_adj)
        except Exception as e:
            log.warning("Failed to query DB prices for missing symbols: %s", e)

    # 3. Recalculate metrics
    holdings = []
    total_value = 0.0

    for item in imported_items:
        sym = item.symbol.upper()
        qty = item.quantity
        avg_price = item.avg_buy_price

        last_price = avg_price
        score = 0.5
        kelly_f = 0.125

        if sym in signals:
            last_price = float(signals[sym].get("current_price") or last_price)
            score = float(signals[sym].get("score") or score)
        elif sym in db_prices:
            last_price = db_prices[sym]

        invested = qty * avg_price
        current_val = qty * last_price
        pnl = current_val - invested
        total_value += current_val

        holdings.append(
            {
                "tkr": sym,
                "score": score,
                "wt": 0.0,
                "pnl": pnl,
                "invested_rs": invested,
                "current_value_rs": current_val,
                "qty": qty,
                "avg_buy_price": avg_price,
                "last_price": last_price,
                "kelly_f": kelly_f,
                "buy_date": item.buy_date,
            }
        )

    # Calculate weights
    if total_value > 0.0:
        for h in holdings:
            h["wt"] = round((h["current_value_rs"] / total_value) * 100.0, 2)

    return holdings


@router.post("/strategy_b/holdings/import")
async def import_holdings(file: UploadFile = File(...)):
    """Parse CSV holdings list and return a preview validation."""
    content = await file.read()
    try:
        csv_text = content.decode("utf-8")
    except UnicodeDecodeError:
        try:
            csv_text = content.decode("latin1")
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Could not parse file encoding. Please upload a standard UTF-8 CSV.",
            )

    reader = csv.reader(io.StringIO(csv_text))
    header = [h.strip().lower() for h in next(reader, [])]

    # Verify columns
    required = ["symbol", "quantity", "avg_buy_price", "buy_date"]
    for col in required:
        if col not in header:
            raise HTTPException(
                status_code=422,
                detail=f"Missing required column '{col}'. Required headers are: symbol, quantity, avg_buy_price, buy_date",
            )

    symbol_idx = header.index("symbol")
    qty_idx = header.index("quantity")
    price_idx = header.index("avg_buy_price")
    date_idx = header.index("buy_date")

    items = []
    for line_num, row in enumerate(reader, start=2):
        if not row or not any(row):
            continue
        try:
            symbol = row[symbol_idx].strip().upper()
            quantity = int(row[qty_idx].strip())
            avg_price = float(row[price_idx].strip())
            buy_date = row[date_idx].strip()

            if not symbol:
                raise ValueError("Symbol cannot be empty")
            if quantity <= 0:
                raise ValueError("Quantity must be greater than zero")
            if avg_price <= 0.0:
                raise ValueError("Average buy price must be positive")

            items.append(
                HoldingImportItem(
                    symbol=symbol,
                    quantity=quantity,
                    avg_buy_price=avg_price,
                    buy_date=buy_date,
                )
            )
        except Exception as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Line {line_num} parsing failed: {exc}. Row values: {row}",
            )

    # Calculate preview metrics
    preview = compute_holdings_metrics(items)
    return {"ok": True, "count": len(preview), "preview": preview}


@router.post("/strategy_b/holdings/commit")
async def commit_holdings(req: CommitRequest):
    """Save holdings list and broadcast via SSE."""
    if not req.holdings:
        raise HTTPException(status_code=400, detail="No holdings provided to commit.")

    try:
        # Calculate full metrics
        holdings = compute_holdings_metrics(req.holdings)

        # Save to file
        HOLDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(HOLDINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(holdings, f, indent=2)

        # Reconstruct updated Strategy B State for SSE server
        from execution.capital_ledger import get_summary

        summary = get_summary()

        seed_capital = summary.get("seed_capital", 25000.0)
        topups_total = summary.get("topups_total", 0.0)
        total_invested = summary.get("total_invested", seed_capital + topups_total)

        total_current_val = sum(h["current_value_rs"] for h in holdings)
        unrealised_pnl = sum(h["pnl"] for h in holdings)
        realised_pnl = summary.get("realised_pnl", 0.0)
        dividend_income = summary.get("dividend_income", 0.0)

        idle_cash = max(0.0, total_invested - sum(h["invested_rs"] for h in holdings))
        total_value = total_current_val + idle_cash
        total_return_pct = (
            ((total_value / total_invested) - 1.0) * 100.0
            if total_invested > 0
            else 0.0
        )

        # Structure as StrategyBState and post to /publish/strategy_b
        import httpx
        from config import SSE_SERVER_URL, SSE_INTERNAL_TOKEN

        model_holdings = []
        for h in holdings:
            model_holdings.append(
                {
                    "tkr": h["tkr"],
                    "score": h["score"],
                    "wt": h["wt"],
                    "pnl": h["pnl"],
                    "invested_rs": h["invested_rs"],
                    "current_value_rs": h["current_value_rs"],
                    "qty": h["qty"],
                    "avg_buy_price": h["avg_buy_price"],
                    "last_price": h["last_price"],
                    "kelly_f": h["kelly_f"],
                }
            )

        # Format dividends
        from strategy_b.engine import _load_dividends_for_symbols

        holding_symbols = {h["tkr"] for h in holdings}
        div_events = _load_dividends_for_symbols(holding_symbols)

        model_dividends = []
        for d in div_events:
            model_dividends.append(
                {
                    "tkr": d.symbol,
                    "ex": d.ex_label,
                    "amt": d.amount_per_share
                    * next((h["qty"] for h in holdings if h["tkr"] == d.symbol), 0),
                    "status": d.status,
                }
            )

        state_payload = {
            "holdings": model_holdings,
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

        headers = {}
        if SSE_INTERNAL_TOKEN:
            headers["X-Internal-Token"] = SSE_INTERNAL_TOKEN

        try:
            with httpx.Client() as client:
                client.post(
                    f"{SSE_SERVER_URL}/publish/strategy_b",
                    json=state_payload,
                    headers=headers,
                    timeout=2.0,
                )
        except Exception as e:
            log.warning("Failed to broadcast updated holdings to SSE: %s", e)

        return {"ok": True, "holdings": holdings}

    except Exception as exc:
        log.error("Commit holdings failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/strategy_b/holdings/export")
async def export_holdings():
    """Download current holdings as a CSV file."""
    holdings = []
    if HOLDINGS_PATH.exists():
        try:
            with open(HOLDINGS_PATH, "r", encoding="utf-8") as f:
                holdings = json.load(f)
        except Exception as e:
            log.error("Failed to load holdings_b.json: %s", e)

    if not holdings:
        try:
            sig_path = Path("data/signals/strategy_b_latest.json")
            if sig_path.exists():
                with open(sig_path, "r", encoding="utf-8") as f:
                    signals = json.load(f)
                    for symbol, data in list(signals.items())[:15]:
                        holdings.append(
                            {
                                "tkr": symbol,
                                "qty": 50,
                                "avg_buy_price": data.get("current_price", 100.0),
                                "buy_date": str(date.today()),
                            }
                        )
        except Exception:
            pass

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["symbol", "quantity", "avg_buy_price", "buy_date"])
    for h in holdings:
        writer.writerow(
            [
                h.get("tkr", h.get("symbol", "")),
                h.get("qty", h.get("quantity", 0)),
                h.get("avg_buy_price", 0.0),
                h.get("buy_date", str(date.today())),
            ]
        )

    from fastapi.responses import Response

    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=holdings_b.csv"},
    )


_intel_cache = {}


@router.get("/stock_intel/{symbol}")
async def get_stock_intel(symbol: str):
    """Retrieve stock intelligence: upcoming/recent earnings, ex-dividend events, and news."""
    import time
    from datetime import date, datetime
    import yfinance as yf
    from yf_session import get_session

    sym = symbol.upper().strip()
    now = time.time()

    # Check cache
    if sym in _intel_cache:
        cached_time, cached_val = _intel_cache[sym]
        if now - cached_time < 3600:  # 1 hour cache
            return cached_val

    # Initialize response dict
    res = {
        "symbol": sym,
        "earnings_date": "—",
        "earnings_countdown": None,
        "ex_div_date": "—",
        "ex_div_amount": 0.0,
        "ex_div_countdown": None,
        "is_ex_div_upcoming": False,
        "news": [],
    }

    # 1. Fetch upcoming/recent dividend from DB
    try:
        from db.connection import get_engine
        from sqlalchemy import select
        from db.models import dividend_ledger

        engine = get_engine()
        today = date.today()

        # Look for upcoming dividend
        stmt = (
            select(dividend_ledger.c.ex_date, dividend_ledger.c.amount_per_share)
            .where(dividend_ledger.c.symbol == sym)
            .where(dividend_ledger.c.ex_date >= today)
            .order_by(dividend_ledger.c.ex_date.asc())
            .limit(1)
        )
        with engine.connect() as conn:
            row = conn.execute(stmt).fetchone()
            if row:
                ex_date = row[0]
                amount = float(row[1])
                res["ex_div_date"] = ex_date.strftime("%Y-%m-%d")
                res["ex_div_amount"] = amount
                res["ex_div_countdown"] = (ex_date - today).days
                res["is_ex_div_upcoming"] = True
            else:
                # Look for past dividend
                stmt = (
                    select(
                        dividend_ledger.c.ex_date, dividend_ledger.c.amount_per_share
                    )
                    .where(dividend_ledger.c.symbol == sym)
                    .where(dividend_ledger.c.ex_date < today)
                    .order_by(dividend_ledger.c.ex_date.desc())
                    .limit(1)
                )
                row = conn.execute(stmt).fetchone()
                if row:
                    ex_date = row[0]
                    amount = float(row[1])
                    res["ex_div_date"] = ex_date.strftime("%Y-%m-%d")
                    res["ex_div_amount"] = amount
                    res["ex_div_countdown"] = -(today - ex_date).days
                    res["is_ex_div_upcoming"] = False
    except Exception as e:
        log.warning("DB dividend query failed for %s: %s", sym, e)

    # 2. Fetch news and earnings from yfinance
    try:
        session = get_session()
        ticker = yf.Ticker(f"{sym}.NS", session=session)

        # Earnings date
        try:
            calendar = ticker.calendar
            if calendar:
                dates = calendar.get("Earnings Date") or calendar.get("Earnings Dates")
                if dates and isinstance(dates, list) and len(dates) > 0:
                    dt = dates[0]
                    if isinstance(dt, (datetime, date)):
                        dt_date = dt if isinstance(dt, date) else dt.date()
                        res["earnings_date"] = dt_date.strftime("%Y-%m-%d")
                        res["earnings_countdown"] = (dt_date - date.today()).days
        except Exception as e:
            log.warning("yf earnings query failed for %s: %s", sym, e)

        # News
        try:
            yf_news = ticker.news
            if yf_news:
                for item in yf_news[:5]:
                    res["news"].append(
                        {
                            "title": item.get("title", ""),
                            "publisher": item.get("publisher", ""),
                            "link": item.get("link", ""),
                            "time": item.get("providerPublishTime", 0),
                        }
                    )
        except Exception as e:
            log.warning("yf news query failed for %s: %s", sym, e)
    except Exception as e:
        log.warning("yf lookup failed for %s: %s", sym, e)

    # Cache response
    _intel_cache[sym] = (now, res)
    return res


@router.get("/strategy_b/panic_alerts")
async def get_strategy_b_panic_alerts():
    """Check Strategy B holdings for large price drops (>=8%) on high volume (>=3x)."""
    import json
    from db.connection import get_engine
    from sqlalchemy import select, desc
    from db.models import adjusted_prices

    # 1. Load holdings
    holdings = []
    if HOLDINGS_PATH.exists():
        try:
            with open(HOLDINGS_PATH, "r", encoding="utf-8") as f:
                holdings = json.load(f)
        except Exception as e:
            log.error("Failed to load holdings_b.json: %s", e)

    if not holdings:
        return {"alerts": []}

    alerts = []
    engine = get_engine()

    for h in holdings:
        symbol = h.get("tkr", "")
        if not symbol:
            continue

        try:
            # Query last 15 trading days for this symbol
            stmt = (
                select(
                    adjusted_prices.c.trade_date,
                    adjusted_prices.c.close_adj,
                    adjusted_prices.c.volume_adj,
                )
                .where(adjusted_prices.c.symbol == symbol)
                .order_by(desc(adjusted_prices.c.trade_date))
                .limit(15)
            )
            with engine.connect() as conn:
                rows = conn.execute(stmt).fetchall()

            if len(rows) < 2:
                continue

            # rows are ordered desc, so rows[0] is today, rows[1] is yesterday
            today_row = rows[0]
            yesterday_row = rows[1]

            today_close = float(today_row[1])
            yesterday_close = float(yesterday_row[1])
            today_vol = float(today_row[2] or 0)

            # calculate drop pct
            drop_pct = ((today_close / yesterday_close) - 1.0) * 100.0

            # calculate 10-day average volume excluding today
            historical_vols = [float(r[2] or 0) for r in rows[1:11]]
            avg_vol_10d = (
                sum(historical_vols) / len(historical_vols) if historical_vols else 0
            )

            vol_mult = today_vol / avg_vol_10d if avg_vol_10d > 0 else 0

            # Condition: drop >= 8% (which means drop_pct <= -8.0) and volume >= 3x (vol_mult >= 3.0)
            if drop_pct <= -8.0 and vol_mult >= 3.0:
                alerts.append(
                    {
                        "symbol": symbol,
                        "drop_pct": round(drop_pct, 2),
                        "volume_multiplier": round(vol_mult, 2),
                        "today_close": today_close,
                        "yesterday_close": yesterday_close,
                    }
                )
        except Exception as e:
            log.warning("Panic check failed for %s: %s", symbol, e)

    return {"alerts": alerts}


# ---------------------------------------------------------------------------
# XIRR — Money-weighted rate of return for Strategy B (handles SIP top-ups)
# ---------------------------------------------------------------------------

NAV_HISTORY_PATH = Path("data/portfolios/nav_history.json")


def _xirr(cashflows: list[tuple[date, float]], guess: float = 0.10) -> float | None:
    """Newton-Raphson XIRR for a list of (date, amount) pairs.
    Negative amount = cash out (investment). Positive = cash in (proceeds/current value).
    Returns annualised rate, or None if no solution found.
    """
    if len(cashflows) < 2:
        return None
    t0 = cashflows[0][0]
    ts = [(cf[0] - t0).days / 365.25 for cf in cashflows]
    vs = [cf[1] for cf in cashflows]

    def npv(r: float) -> float:
        return sum(vs[i] / (1 + r) ** ts[i] for i in range(len(vs)))

    def dnpv(r: float) -> float:
        return sum(-ts[i] * vs[i] / (1 + r) ** (ts[i] + 1) for i in range(len(vs)))

    rate = guess
    for _ in range(200):
        f, df = npv(rate), dnpv(rate)
        if abs(df) < 1e-12:
            break
        new_rate = rate - f / df
        if abs(new_rate - rate) < 1e-8:
            return new_rate
        rate = max(-0.9999, new_rate)  # prevent div-by-zero on (1+r)^t
    return None


def last_session_pnl(
    holdings: list[dict], closes: dict[str, list[tuple[date, float]]]
) -> dict:
    """
    P&L of current holdings over the last stored session.

    ``closes`` maps symbol → [(latest date, close), (previous date, close)].
    A holding without two closes, or whose latest close is older than the
    others, is listed in ``missing`` instead of being estimated.
    """
    latest = max((rows[0][0] for rows in closes.values() if rows), default=None)
    pnl, prior, missing = 0.0, 0.0, []
    for holding in holdings:
        symbol, qty = holding.get("tkr"), holding.get("qty") or 0
        rows = closes.get(symbol, [])
        if len(rows) < 2 or rows[0][0] != latest:
            missing.append(symbol)
            continue
        pnl += qty * (rows[0][1] - rows[1][1])
        prior += qty * rows[1][1]

    if prior <= 0:
        return {"pnl": None, "pct": None, "as_of": None, "missing": sorted(missing)}
    return {
        "pnl": round(pnl, 2),
        "pct": round(pnl / prior * 100, 2),
        "as_of": latest.isoformat(),
        "missing": sorted(missing),
    }


@router.get("/portfolio/last_session_pnl")
async def get_last_session_pnl():
    """Strategy B P&L for the last session held in the database."""
    holdings: list[dict] = []
    if HOLDINGS_PATH.exists():
        try:
            holdings = json.loads(HOLDINGS_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise HTTPException(500, f"Failed to read holdings: {exc}") from exc
    if not holdings:
        return last_session_pnl([], {})

    from sqlalchemy import select

    from db.connection import get_engine
    from db.models import ohlcv_raw

    closes: dict[str, list[tuple[date, float]]] = {}
    with get_engine().connect() as conn:
        for holding in holdings:
            rows = conn.execute(
                select(ohlcv_raw.c.trade_date, ohlcv_raw.c.close)
                .where(ohlcv_raw.c.symbol == holding.get("tkr"))
                .where(ohlcv_raw.c.close.is_not(None))
                .order_by(ohlcv_raw.c.trade_date.desc())
                .limit(2)
            ).fetchall()
            closes[holding.get("tkr")] = [(r[0], float(r[1])) for r in rows]
    return last_session_pnl(holdings, closes)


@router.get("/portfolio/xirr")
async def get_portfolio_xirr():
    """Compute money-weighted IRR (XIRR) for Strategy B from committed holdings."""
    if not HOLDINGS_PATH.exists():
        return {
            "xirr_pct": None,
            "message": "No holdings data yet — import via CSV first.",
        }

    try:
        with open(HOLDINGS_PATH, "r", encoding="utf-8") as f:
            holdings = json.load(f)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read holdings: {exc}")

    if not holdings:
        return {"xirr_pct": None, "message": "Holdings list is empty."}

    # Build cashflows: each purchase is a negative (outflow), current value is positive (inflow)
    today = date.today()
    cashflows: list[tuple[date, float]] = []

    total_current_value = 0.0
    for h in holdings:
        qty = h.get("qty") or 0
        avg_price = h.get("avg_buy_price") or 0.0
        buy_date_str = h.get("buy_date", "")
        current_value = h.get("current_value_rs") or (qty * avg_price)

        if qty <= 0 or avg_price <= 0:
            continue

        try:
            buy_date = date.fromisoformat(buy_date_str) if buy_date_str else today
        except ValueError:
            buy_date = today

        invested = qty * avg_price
        cashflows.append((buy_date, -invested))  # negative = outflow
        total_current_value += current_value

    if not cashflows:
        return {"xirr_pct": None, "message": "No valid cashflows to compute XIRR."}

    # Terminal positive cashflow: current portfolio value at today's date
    cashflows.append((today, total_current_value))
    cashflows.sort(key=lambda x: x[0])

    try:
        rate = _xirr(cashflows)
    except Exception as exc:
        log.warning("XIRR computation failed: %s", exc)
        rate = None

    if rate is None:
        return {
            "xirr_pct": None,
            "message": "XIRR did not converge — not enough history or data quality issue.",
        }

    return {
        "xirr_pct": round(rate * 100, 2),
        "total_current_value": round(total_current_value, 2),
        "n_cashflows": len(cashflows),
        "computed_at": today.isoformat(),
    }


# ---------------------------------------------------------------------------
# Portfolio NAV history — daily equity curve for real Strategy B capital
# ---------------------------------------------------------------------------


@router.get("/portfolio/nav_history")
async def get_portfolio_nav_history():
    """Return daily portfolio NAV snapshots for Strategy B equity curve chart."""
    if not NAV_HISTORY_PATH.exists():
        return {
            "history": [],
            "message": "No NAV history yet. Snapshots recorded daily at 16:15 IST after market close.",
        }

    try:
        with open(NAV_HISTORY_PATH, "r", encoding="utf-8") as f:
            history = json.load(f)
        return {"history": history}
    except Exception as exc:
        log.error("Failed to read nav_history.json: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


def record_nav_snapshot() -> dict:
    """Record today's Strategy B portfolio value to the NAV history file.
    Called by the scheduler daily at 16:15 IST. Returns the recorded row.
    """
    today = date.today().isoformat()

    holdings: list[dict] = []
    if HOLDINGS_PATH.exists():
        try:
            with open(HOLDINGS_PATH, "r", encoding="utf-8") as f:
                holdings = json.load(f)
        except Exception as exc:
            log.warning("NAV snapshot: could not read holdings: %s", exc)
            return {}

    portfolio_value = sum(h.get("current_value_rs") or 0.0 for h in holdings)
    invested_capital = sum(
        (h.get("qty") or 0) * (h.get("avg_buy_price") or 0.0) for h in holdings
    )

    row = {
        "date": today,
        "portfolio_value": round(portfolio_value, 2),
        "invested_capital": round(invested_capital, 2),
        "n_holdings": len(holdings),
    }

    history: list[dict] = []
    if NAV_HISTORY_PATH.exists():
        try:
            with open(NAV_HISTORY_PATH, "r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            history = []

    # Upsert: replace existing entry for today if present
    history = [h for h in history if h.get("date") != today]
    history.append(row)
    history.sort(key=lambda x: x["date"])

    NAV_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(NAV_HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    log.info("Portfolio NAV snapshot recorded: %s = ₹%.0f", today, portfolio_value)
    return row
