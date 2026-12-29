import os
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
# Nifty 500 Universe — canonical NSE ticker list (update quarterly from
# https://www.nseindia.com/products-services/indices-nifty500-index).
# Used by fetch_nse_universe() to seed the equities table and bulk-fetch OHLCV.
# Symbols are the raw NSE trading symbols (no ".NS" suffix).
# ---------------------------------------------------------------------------
NIFTY_500_UNIVERSE: list[str] = [
    # ── Nifty 50 ──────────────────────────────────────────────────────────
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
    # ── Nifty Next 50 ─────────────────────────────────────────────────────
    "ADANIENT",
    "AMBUJACEM",
    "ACC",
    "BERGEPAINT",
    "BOSCHLTD",
    "CANBK",
    "CHOLAFIN",
    "COLPAL",
    "DABUR",
    "DLF",
    "EMAMILTD",
    "GODREJCP",
    "GODREJPROP",
    "HAVELLS",
    "ICICIGI",
    "ICICIPRULI",
    "INDUSTOWER",
    "JINDALSTEL",
    "JUBLFOOD",
    "LICI",
    "LTM",
    "MARICO",
    "MPHASIS",
    "NAVINFLUOR",
    "OBEROIRLTY",
    "OFSS",
    "PAGEIND",
    "PERSISTENT",
    "PETRONET",
    "PIIND",
    "RECLTD",
    "PFC",
    "IRFC",
    "RVNL",
    "IRCON",
    "IRCTC",
    "CONCOR",
    "NMDC",
    "SAIL",
    "HINDPETRO",
    "BANKBARODA",
    "UNIONBANK",
    "PNB",
    "NAUKRI",
    "TATAELXSI",
    "TATACOMM",
    "ADANIGREEN",
    "ADANITRANS",
    "LODHA",
    "ETERNAL",
    # ── IT & Technology ───────────────────────────────────────────────────
    "COFORGE",
    "KPIT",
    "CYIENT",
    "BIRLASOFT",
    "SONATA",
    "ZENSAR",
    "NIIT",
    "MPHASIS",
    "HEXAWARE",
    "RATEGAIN",
    "BSOFT",
    "LTTS",
    # ── Banks ─────────────────────────────────────────────────────────────
    "FEDERALBNK",
    "IDFCFIRSTB",
    "BANDHANBNK",
    "YESBANK",
    "RBLBANK",
    "IOB",
    "CENTRALBK",
    "MAHABANK",
    "BANKINDIA",
    "KARURVYSYA",
    "DCBBANK",
    "UJJIVANSFB",
    "AUBANK",
    "EQUITASBNK",
    "FINOPB",
    "SURYODAY",
    # ── NBFCs / Wealth ─────────────────────────────────────────────────────
    "MUTHOOTFIN",
    "MANAPPURAM",
    "AAVAS",
    "CANFINHOME",
    "LTFH",
    "PNBHOUSING",
    "SBICARD",
    "CDSL",
    "BSE",
    "MCX",
    "MOTILALOFS",
    "IIFL",
    "ISEC",
    "ANGELONE",
    "HDFCAMC",
    "NIPPONLIFE",
    "UTIAMC",
    # ── Insurance ─────────────────────────────────────────────────────────
    "STARHEALTH",
    "NIACL",
    "GICRE",
    # ── Pharma & Healthcare ───────────────────────────────────────────────
    "BIOCON",
    "AUROPHARMA",
    "LUPIN",
    "TORNTPHARM",
    "ALKEM",
    "GLENMARK",
    "IPCA",
    "GRANULES",
    "LALPATHLAB",
    "METROPOLIS",
    "NATCOPHARM",
    "PFIZER",
    "ABBOTINDIA",
    "SANOFI",
    "JBCHEPHARM",
    "SUVEN",
    "IOLCP",
    "FLUOROCHEM",
    "CLEAN",
    "VINATIORGA",
    "NAVINFLUO",
    "SEQUENT",
    "STRIDES",
    "APLLTD",
    "WOCKPHARMA",
    "FORTIS",
    # ── Auto & Ancillaries ────────────────────────────────────────────────
    "TVSMOTORS",
    "ASHOKLEY",
    "TVSMOTOR",
    "MRF",
    "BALKRISIND",
    "APOLLOTYRE",
    "CEATLTD",
    "MOTHERSON",
    "EXIDEIND",
    "AMARARAJA",
    "ESCORTS",
    "MAHINDCIE",
    "SUNDRMFAST",
    "SUPRAJIT",
    "GABRIEL",
    "SUBROS",
    "ENDURANCE",
    "BHARATFORG",
    # ── Energy & Oil & Gas ────────────────────────────────────────────────
    "IOC",
    "MRPL",
    "GAIL",
    "GSPL",
    "MGL",
    "IGL",
    "ATGL",
    "PETRONET",
    "CASTROLIND",
    "GULFOILCORP",
    # ── Power & Utilities ─────────────────────────────────────────────────
    "ADANIPOWER",
    "TATAPOWER",
    "CESC",
    "TORNTPOWER",
    "NHPC",
    "SJVN",
    "IREDA",
    "SUZLON",
    "RPOWER",
    "JSWENERGY",
    "GREENKO",
    "KALPATPOWR",
    "OLECTRA",
    "TPDDL",
    "GIPCL",
    # ── Metals & Mining ───────────────────────────────────────────────────
    "NATIONALUM",
    "HINDZINC",
    "VEDL",
    "APLAPOLLO",
    "APL",
    "RATNAMANI",
    "WELSPUNIND",
    "JSWHL",
    "MSTEEL",
    "KIOCL",
    "GMRINFRA",
    "NSLNISP",
    "LLOYDSME",
    "HGINFRA",
    "HEG",
    "GRAPHITE",
    # ── Cement & Building Materials ───────────────────────────────────────
    "RAMCOCEM",
    "JKCEMENT",
    "JKLAKSHMI",
    "HEIDELBERG",
    "BIRLACORP",
    "SAURASHCEM",
    "STARCEMENT",
    "NCLIND",
    "KAJARIACER",
    "ORIENTBELL",
    "SOMANYCER",
    "CERA",
    # ── Infrastructure & Capital Goods ────────────────────────────────────
    "NBCC",
    "NCC",
    "KEC",
    "ENGINERSIN",
    "BHEL",
    "PRAJ",
    "GRINDWELL",
    "SCHAEFFLER",
    "SKF",
    "ABB",
    "SIEMENS",
    "CUMMINSIND",
    "THERMAX",
    "VOLTAS",
    "BLUESTARCO",
    "HAVELLS",
    "HONAUT",
    "KENNAMET",
    "TIINDIA",
    "BPCL",
    # ── Consumer / FMCG ──────────────────────────────────────────────────
    "VARUNBEV",
    "RADICO",
    "UNITEDBRWR",
    "MCDOWELL-N",
    "KANSAINER",
    "PIDILITIND",
    "ASTRAL",
    "SUPREMEIND",
    "NILKAMAL",
    "VGUARD",
    "CROMPTON",
    "ORIENTELEC",
    "POLYCAB",
    "FINOLEX",
    "KEI",
    "RATNAMANI",
    "BAJAJCON",
    # ── Retail & Consumer Discretionary ──────────────────────────────────
    "TRENT",
    "SHOPERSTOP",
    "METROBRAND",
    "VMART",
    "WESTLIFE",
    "DEVYANI",
    "JUBILANT",
    "SAPPHIRE",
    "RESTAURANTS",
    "NYKAA",
    # ── Real Estate ───────────────────────────────────────────────────────
    "PRESTIGE",
    "BRIGADE",
    "SOBHA",
    "KOLTEPATIL",
    "SUNTECK",
    "GODREJPROP",
    "PHOENIXLTD",
    "EMBASSY",
    "MINDSPACE",
    # ── Media & Entertainment ────────────────────────────────────────────
    "ZEEL",
    "SUNTV",
    "NETWORK18",
    "TV18BRDCST",
    "PVRINOX",
    "INOXWIND",
    # ── Logistics & Transportation ────────────────────────────────────────
    "TCIEXPRESS",
    "DELHIVERY",
    "BLUEDART",
    "GATI",
    "VRL",
    "MAHLOG",
    # ── Specialty Chemicals ───────────────────────────────────────────────
    "DEEPAKNTR",
    "FINEORG",
    "TATACHEM",
    "GHCL",
    "GNFC",
    "AARTI",
    "AARTIIND",
    "NOCIL",
    "ULTRAMARINE",
    "NEOGEN",
    "CAMLIN",
    # ── Agri & Fertilisers ────────────────────────────────────────────────
    "COROMANDEL",
    "CHAMBLFERT",
    "GNFC",
    "IFFCO",
    "GSFC",
    "KRBL",
    "LT",
    "BAJAJHINDSG",
    "DHAMPUR",
    "BALRAMCHIN",
    # ── Hotels & Travel ───────────────────────────────────────────────────
    "IHCL",
    "EIH",
    "MAHINDHOLIDAY",
    "LEMON TREE",
    "LEMONTREE",
    "CHALET",
    "THOMAS COOK",
    "THOMASCOOK",
    # ── Telecom & Internet ────────────────────────────────────────────────
    "MTNL",
    "INFOEDGE",
    "JUSTDIAL",
    "INDIAMART",
    "MAKEMYTRIP",
    # ── Defence ──────────────────────────────────────────────────────────
    "HAL",
    "BEL",
    "BEML",
    "MTAR",
    "PARAS",
    "COCHINSHIP",
    "MDL",
    "GRSE",
    "MIDHANI",
    # ── Diversified / Conglomerates ───────────────────────────────────────
    "TATAINVEST",
    "KALYANKJIL",
    "GOLDBEES",
    "RITES",
    "RAILTEL",
    "MAZAGON",
    "AETHER",
    "DXGEAR",
]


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
