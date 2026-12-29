"""
Curated seed list for v4_symbols_hybrid.json (~200 NSE equities).

Tiers by liquidity (used by the Phase 3a slippage model):
  Tier 1 — Nifty 50:            slippage multiplier 1.0  (tightest spreads)
  Tier 2 — Nifty Next 50 + F&O: slippage multiplier 1.5
  Tier 3 — Midcap 150 subset:   slippage multiplier 2.5

Tokens and ISINs are NOT stored here — they come from the live Upstox
instrument master at build time. Never hardcode tokens or ISINs in this file.

STALE_REVIEW_FLAGS: symbols with recent demergers, renames, or share-class
changes that may produce a mismatched ISIN in the Upstox master. Verify
manually before first live run.
"""

# ---------------------------------------------------------------------------
# Tier 1 — Nifty 50 (50 symbols)
# ---------------------------------------------------------------------------
NIFTY_50: list[str] = [
    "RELIANCE",
    "TCS",
    "HDFCBANK",
    "BHARTIARTL",
    "ICICIBANK",
    "INFOSYS",
    "SBIN",
    "LT",
    "HINDUNILVR",
    "ITC",
    "BAJFINANCE",
    "HCLTECH",
    "MARUTI",
    "SUNPHARMA",
    "TMPV",
    "ULTRACEMCO",
    "ADANIENT",
    "KOTAKBANK",
    "TITAN",
    "BAJAJFINSV",
    "ASIANPAINT",
    "AXISBANK",
    "WIPRO",
    "NTPC",
    "COALINDIA",
    "POWERGRID",
    "JSWSTEEL",
    "TECHM",
    "INDUSINDBK",
    "DRREDDY",
    "TATASTEEL",
    "ONGC",
    "EICHERMOT",
    "CIPLA",
    "NESTLEIND",
    "DIVISLAB",
    "BPCL",
    "APOLLOHOSP",
    "ADANIPORTS",
    "GRASIM",
    "HEROMOTOCO",
    "M&M",
    "BRITANNIA",
    "SHRIRAMFIN",
    "TRENT",
    "BEL",
    "HINDALCO",
    "SBILIFE",
    "HDFCLIFE",
    "LTM",
]

# ---------------------------------------------------------------------------
# Tier 2a — Nifty Next 50 (~45 symbols)
# ---------------------------------------------------------------------------
NIFTY_NEXT_50: list[str] = [
    "BANKBARODA",
    "SIEMENS",
    "PIDILITIND",
    "HAVELLS",
    "MUTHOOTFIN",
    "DMART",
    "BAJAJ-AUTO",
    "GODREJCP",
    "SRF",
    "NAUKRI",
    "LUPIN",
    "CHOLAFIN",
    "TORNTPHARM",
    "HAL",
    "ICICIGI",
    "IRCTC",
    "ETERNAL",
    "PETRONET",
    "POLYCAB",
    "PERSISTENT",
    "COFORGE",
    "MCDOWELL-N",
    "HDFCAMC",
    "MARICO",
    "AUROPHARMA",
    "BOSCHLTD",
    "CUMMINSIND",
    "ASTRAL",
    "ALKEM",
    "MOTHERSON",
    "TATACOMM",
    "ABB",
    "CONCOR",
    "INDHOTEL",
    "OFSS",
    "ICICIPRULI",
    "PIIND",
    "TVSMOTOR",
    "GAIL",
    "TIINDIA",
    "MANKIND",
    "LODHA",
    "MAXHEALTH",
    "CGPOWER",
    "ZYDUSLIFE",
]

# ---------------------------------------------------------------------------
# Tier 2b — High-volume F&O momentum names (~40 symbols)
# ---------------------------------------------------------------------------
FNO_MOMENTUM: list[str] = [
    "DLF",
    "PNB",
    "BHEL",
    "SAIL",
    "RECLTD",
    "PFC",
    "IREDA",
    "NHPC",
    "RVNL",
    "IRFC",
    "SUZLON",
    "YESBANK",
    "CANBK",
    "OBEROIRLTY",
    "PRESTIGE",
    "JUBLFOOD",
    "TATACHEM",
    "AMBUJACEM",
    "ACC",
    "HINDZINC",
    "TORNTPOWER",
    "VOLTAS",
    "GODREJPROP",
    "MPHASIS",
    "LTTS",
    "KPITTECH",
    "HFCL",
    "NLCINDIA",
    "IDFCFIRSTB",
    "FEDERALBNK",
    "RBLBANK",
    "NYKAA",
    "POLICYBZR",
    "DELHIVERY",
    "IDEA",
    "VEDL",
    "ADANIGREEN",
    "ADANIPOWER",
    "ANGELONE",
    "KALYANKJIL",
]

# ---------------------------------------------------------------------------
# Tier 3 — Midcap 150 subset (~40 symbols)
# ---------------------------------------------------------------------------
MIDCAP_SUBSET: list[str] = [
    "DIXON",
    "SOLARIND",
    "FINCABLES",
    "JKCEMENT",
    "RAMCOCEM",
    "STARHEALTH",
    "NAZARA",
    "EMAMILTD",
    "METROPOLIS",
    "EQUITAS",
    "UJJIVAN",
    "ESABINDIA",
    "GRINDWELL",
    "JUBLPHARMA",
    "NAVINFLUOR",
    "SUNTV",
    "PVRINOX",
    "INOXWIND",
    "BIKAJI",
    "KAYNES",
    "IIFL",
    "FIVESTAR",
    "EXIDEIND",
    "MRF",
    "BALKRISIND",
    "CROMPTON",
    "SPARC",
    "MFSL",
    "NATIONALUM",
    "MRPL",
    "GNFC",
    "GSFC",
    "MAHINDCIE",
    "SOBHA",
    "THYROCARE",
    "JINDALSAW",
    "GESHIP",
    "JINDALSTL",
    "GRPLTD",
    "SEQUENT",
]

# ---------------------------------------------------------------------------
# Aggregate + tier map
# ---------------------------------------------------------------------------
SEED_SYMBOLS: list[str] = NIFTY_50 + NIFTY_NEXT_50 + FNO_MOMENTUM + MIDCAP_SUBSET

LIQUIDITY_TIER: dict[str, int] = (
    {s: 1 for s in NIFTY_50}
    | {s: 2 for s in NIFTY_NEXT_50}
    | {s: 2 for s in FNO_MOMENTUM}
    | {s: 3 for s in MIDCAP_SUBSET}
)

# Symbols that had recent corporate actions (demerger, rename, share-class
# change) which may cause Upstox to return a different ISIN than expected.
# Verify these manually against NSE corporate filings before first use.
STALE_REVIEW_FLAGS: set[str] = {
    "IDEA",  # Vodafone Idea — multiple restructurings; ISIN may vary
    "YESBANK",  # post-reconstruction share class
    "RBLBANK",  # capital raise events changed float
    "NYKAA",  # bonus-share structural changes
    "POLICYBZR",  # recent demerger from PB Fintech group
    "DELHIVERY",  # recent demerger / listing
    "MOTHERSON",  # merged with Samvardhana entity — verify ISIN
    "IREDA",  # recent IPO — confirm ISIN stability
    "RVNL",  # PSU disinvestment — confirm current ISIN
}
