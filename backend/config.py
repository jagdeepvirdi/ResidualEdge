import csv
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///residualedge.db")
SSE_SERVER_URL: str = os.getenv("SSE_SERVER_URL", "http://localhost:8765")

KITE_API_KEY: str = os.getenv("KITE_API_KEY", "")
KITE_ACCESS_TOKEN: str = os.getenv("KITE_ACCESS_TOKEN", "")

DATA_START_DATE: str = os.getenv("DATA_START_DATE", "2015-01-01")
DATA_END_DATE: str = os.getenv(
    "DATA_END_DATE", ""
)  # last day to fetch; empty → latest completed day

OVB_WINDOW_DAYS: int = int(os.getenv("OVB_WINDOW_DAYS", "252"))
OVB_FLAG_THRESHOLD: float = float(os.getenv("OVB_FLAG_THRESHOLD", "0.10"))

# Strategy A — Idiosyncratic Residual Engine
STRATEGY_A_WINDOW_DAYS: int = int(os.getenv("STRATEGY_A_WINDOW_DAYS", "252"))
STRATEGY_A_Z_THRESHOLD: float = float(os.getenv("STRATEGY_A_Z_THRESHOLD", "2.0"))
STRATEGY_A_BETA_LIMIT: float = float(os.getenv("STRATEGY_A_BETA_LIMIT", "0.15"))

# Strategy B — Saturated Capital Compounder
STRATEGY_B_CAPITAL: float = float(os.getenv("STRATEGY_B_CAPITAL", "25000"))
STRATEGY_B_TOP_N: int = int(os.getenv("STRATEGY_B_TOP_N", "15"))
STRATEGY_B_EN_ALPHA: float = float(os.getenv("STRATEGY_B_EN_ALPHA", "0.01"))
STRATEGY_B_EN_L1_RATIO: float = float(os.getenv("STRATEGY_B_EN_L1_RATIO", "0.5"))
STRATEGY_B_MAX_WEIGHT: float = float(os.getenv("STRATEGY_B_MAX_WEIGHT", "0.15"))

# Transaction cost model — NSE CNC delivery (FY 2024-25 rates; update if SEBI/NSE changes them)
COST_STT_PCT: float = float(os.getenv("COST_STT_PCT", "0.1"))  # % per side, delivery
COST_EXCHANGE_PCT: float = float(
    os.getenv("COST_EXCHANGE_PCT", "0.00335")
)  # % per side, NSE
COST_SEBI_PCT: float = float(os.getenv("COST_SEBI_PCT", "0.0001"))  # % per side
COST_STAMP_PCT: float = float(os.getenv("COST_STAMP_PCT", "0.015"))  # % buy-side only
COST_GST_RATE: float = float(
    os.getenv("COST_GST_RATE", "0.18")
)  # fraction on non-STT charges
COST_BROKERAGE_RS: float = float(
    os.getenv("COST_BROKERAGE_RS", "0")
)  # ₹ flat per trade
COST_DP_CHARGE_RS: float = float(
    os.getenv("COST_DP_CHARGE_RS", "15.93")
)  # ₹ demat charge per stock sold
COST_SLIPPAGE_BASE_PCT: float = float(os.getenv("COST_SLIPPAGE_BASE_PCT", "0.03"))
COST_SLIPPAGE_MIN_PCT: float = float(os.getenv("COST_SLIPPAGE_MIN_PCT", "0.02"))
COST_SLIPPAGE_MAX_PCT: float = float(os.getenv("COST_SLIPPAGE_MAX_PCT", "0.05"))

SSE_INTERNAL_TOKEN: str = os.getenv(
    "SSE_INTERNAL_TOKEN", ""
)  # shared secret for POST endpoints; empty = dev mode (no auth)

# Execution safety
# Master kill switch — False (default) means ALL orders go to PaperMatcher.
# Set to True only when Kite credentials are configured and production trading is intended.
EXECUTION_LIVE_ORDERS_ENABLED: bool = (
    os.getenv("EXECUTION_LIVE_ORDERS_ENABLED", "false").lower() == "true"
)

# Kite Connect credentials (used by execution.kite_client only; never by Strategy A)
KITE_API_SECRET: str = os.getenv("KITE_API_SECRET", "")
KITE_TOTP_SECRET: str = os.getenv("KITE_TOTP_SECRET", "")
KITE_USER_ID: str = os.getenv("KITE_USER_ID", "")
KITE_PASSWORD: str = os.getenv("KITE_PASSWORD", "")

# Risk gatekeeper
RISK_VOL_WINDOW_DAYS: int = int(os.getenv("RISK_VOL_WINDOW_DAYS", "14"))
RISK_VOL_THRESHOLD_DEFAULT: float = float(
    os.getenv("RISK_VOL_THRESHOLD_DEFAULT", "40.0")
)  # annualised %, e.g. 40 = 40 %/yr
RISK_KELLY_HALF: bool = os.getenv("RISK_KELLY_HALF", "true").lower() == "true"
RISK_KELLY_WIN_RATE: float = float(os.getenv("RISK_KELLY_WIN_RATE", "0.55"))
RISK_KELLY_AVG_WIN: float = float(
    os.getenv("RISK_KELLY_AVG_WIN", "0.02")
)  # 2 % avg winning trade
RISK_KELLY_AVG_LOSS: float = float(
    os.getenv("RISK_KELLY_AVG_LOSS", "0.018")
)  # 1.8 % avg losing trade
RISK_INTRADAY_HALT_THRESHOLD_PCT: float = float(
    os.getenv("RISK_INTRADAY_HALT_THRESHOLD_PCT", "-3.0")
)  # % portfolio P&L; auto-arms kill switch when breached intraday

LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
YFINANCE_BATCH_SIZE: int = int(os.getenv("YFINANCE_BATCH_SIZE", "10"))

# Strategy C — JARVIS Intraday Backtester
# ACCESS_TOKEN must never be logged in full — mask to first/last 4 chars only.
UPSTOX_ACCESS_TOKEN: str = os.getenv("UPSTOX_ACCESS_TOKEN", "")
STRATEGY_C_DATA_DIR: str = os.getenv("STRATEGY_C_DATA_DIR", "data/strategy_c")
STRATEGY_C_MONTHS_BACK: int = int(os.getenv("STRATEGY_C_MONTHS_BACK", "5"))
STRATEGY_C_CHUNK_DAYS: int = int(os.getenv("STRATEGY_C_CHUNK_DAYS", "29"))
STRATEGY_C_SLEEP_SEC: float = float(os.getenv("STRATEGY_C_SLEEP_SEC", "0.4"))
STRATEGY_C_N_TRIALS: int = int(os.getenv("STRATEGY_C_N_TRIALS", "200"))
STRATEGY_C_TRAIN_WEEKS: int = int(os.getenv("STRATEGY_C_TRAIN_WEEKS", "6"))
STRATEGY_C_TEST_WEEKS: int = int(os.getenv("STRATEGY_C_TEST_WEEKS", "3"))


# ---------------------------------------------------------------------------
# Stock universe. data/equity_universe.csv is the only list of members; refresh
# it with ingestion.equity_universe.refresh_from_niftyindices().
# ---------------------------------------------------------------------------
# Large caps listed first: callers take slices from the front. Not checked
# against the current Nifty 50.
_LEADING_SYMBOLS: list[str] = [
    "RELIANCE",
    "TCS",
    "HDFCBANK",
    "INFY",
    "ICICIBANK",
    "HINDUNILVR",
    "SBIN",
    "BHARTIARTL",
    "KOTAKBANK",
    "ITC",
    "LT",
    "AXISBANK",
    "BAJFINANCE",
    "MARUTI",
    "ASIANPAINT",
    "SUNPHARMA",
    "TITAN",
    "NESTLEIND",
    "WIPRO",
    "ULTRACEMCO",
    "HCLTECH",
    "DMART",
    "POWERGRID",
    "ONGC",
    "NTPC",
    "TECHM",
    "JSWSTEEL",
    "COALINDIA",
    "GRASIM",
    "CIPLA",
    "BAJAJFINSV",
    "TMPV",
    "TMCV",
    "HDFCLIFE",
    "SBILIFE",
    "BPCL",
    "TATASTEEL",
    "INDUSINDBK",
    "TATACONSUM",
    "HINDALCO",
    "DIVISLAB",
    "DRREDDY",
    "EICHERMOT",
    "SHREECEM",
    "APOLLOHOSP",
    "ADANIPORTS",
    "BRITANNIA",
    "M&M",
    "BAJAJ-AUTO",
    "HEROMOTOCO",
    "UPL",
]


def _load_universe_symbols() -> list[str]:
    path = Path(__file__).resolve().parent.parent / "data" / "equity_universe.csv"
    with path.open(encoding="utf-8") as fh:
        members = [row["symbol"] for row in csv.DictReader(fh)]
    lead = [s for s in _LEADING_SYMBOLS if s in members]
    return lead + [s for s in members if s not in set(lead)]


NIFTY_500_UNIVERSE: list[str] = _load_universe_symbols()


# Strategy E — Medallion-X Statistical Arbitrage (Paper Only)
STRATEGY_E_ENTRY_Z: float = float(os.getenv("STRATEGY_E_ENTRY_Z", "2.0"))
STRATEGY_E_EXIT_Z: float = float(os.getenv("STRATEGY_E_EXIT_Z", "0.5"))
STRATEGY_E_STOP_Z: float = float(os.getenv("STRATEGY_E_STOP_Z", "3.5"))
STRATEGY_E_NOTIONAL: float = float(
    os.getenv("STRATEGY_E_NOTIONAL", "25000")
)  # ₹ per leg
STRATEGY_E_COINT_PVALUE: float = float(
    os.getenv("STRATEGY_E_COINT_PVALUE", "0.05")
)  # EG test threshold
STRATEGY_E_MIN_SHARPE: float = float(
    os.getenv("STRATEGY_E_MIN_SHARPE", "0.2")
)  # OOS Sharpe floor
STRATEGY_E_HEALTH_PVALUE_WARN: float = float(
    os.getenv("STRATEGY_E_HEALTH_PVALUE_WARN", "0.10")
)  # weekly health warn
STRATEGY_E_PAIRS_MAX_AGE_DAYS: int = int(
    os.getenv("STRATEGY_E_PAIRS_MAX_AGE_DAYS", "180")
)  # stale params warning


def mask_token(token: Optional[str]) -> str:
    """Return first-4…last-4 chars only. Safe to log."""
    if not token:
        return "<not set>"
    if len(token) <= 8:
        return "*" * len(token)
    return f"{token[:4]}…{token[-4:]}"


# Daily Brief AI Research Layer
ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
TAVILY_API_KEY: str = os.getenv("TAVILY_API_KEY", "")
BRAVE_SEARCH_API_KEY: str = os.getenv("BRAVE_SEARCH_API_KEY", "")

# Telegram Notifier (Strategy B live trades, Strategy E paper trades, Brahma-AI alerts)
# Leave empty to disable Telegram; notifier falls back to log-only.
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")
