from sqlalchemy import (
    BigInteger, Boolean, Column, Date, DateTime, ForeignKey,
    Integer, MetaData, Numeric, String, Table, Text, UniqueConstraint,
)

# SQLite only auto-generates rowid for columns declared as "INTEGER PRIMARY KEY" (column-level).
# BIGINT PRIMARY KEY does NOT qualify. Use Integer for all surrogate PKs; SQLite
# stores integers as up to 8 bytes regardless of declared type.
_PK = Integer

metadata = MetaData()

equities = Table(
    "equities", metadata,
    Column("symbol",           String(20),  primary_key=True),
    Column("name",             String(200)),
    Column("isin",             String(12),  unique=True, nullable=True),
    Column("sector",           String(100), nullable=True),
    Column("industry",         String(100), nullable=True),
    Column("listing_date",     Date,        nullable=True),
    Column("delisting_date",   Date,        nullable=True),
    Column("delisting_reason", String(300), nullable=True),
    Column("is_active",        Boolean,     default=True),
    Column("yf_symbol",        String(30),  nullable=True),   # e.g. "RELIANCE.NS"
    Column("created_at",       DateTime(timezone=True)),
    Column("updated_at",       DateTime(timezone=True)),
)

ohlcv_raw = Table(
    "ohlcv_raw", metadata,
    Column("id",          _PK,        primary_key=True),
    Column("symbol",      String(20), ForeignKey("equities.symbol"), nullable=False),
    Column("trade_date",  Date,       nullable=False),
    Column("open",        Numeric(14, 4)),
    Column("high",        Numeric(14, 4)),
    Column("low",         Numeric(14, 4)),
    Column("close",       Numeric(14, 4)),
    Column("volume",      BigInteger),
    Column("source",      String(20), default="yfinance"),
    Column("ingested_at", DateTime(timezone=True)),
    UniqueConstraint("symbol", "trade_date", name="uq_ohlcv_raw"),
)

corporate_actions = Table(
    "corporate_actions", metadata,
    Column("id",          _PK,        primary_key=True),
    Column("symbol",      String(20), ForeignKey("equities.symbol"), nullable=False),
    Column("action_type", String(20), nullable=False),  # split|bonus|rights|dividend
    Column("ex_date",     Date,       nullable=False),
    Column("ratio",       Numeric(12, 6), nullable=True),   # for split/bonus: new/old
    Column("amount",      Numeric(14, 4), nullable=True),   # for dividend: per-share INR
    Column("record_date", Date,           nullable=True),
    Column("source",      String(20),     default="yfinance"),
    Column("created_at",  DateTime(timezone=True)),
    UniqueConstraint("symbol", "action_type", "ex_date", name="uq_corp_action"),
)

dividend_ledger = Table(
    "dividend_ledger", metadata,
    Column("id",               _PK,        primary_key=True),
    Column("symbol",           String(20), ForeignKey("equities.symbol"), nullable=False),
    Column("ex_date",          Date,       nullable=False),
    Column("record_date",      Date,       nullable=True),
    Column("payout_date",      Date,       nullable=True),
    Column("amount_per_share", Numeric(14, 4), nullable=False),
    Column("currency",         String(5),  default="INR"),
    Column("cash_credited",    Boolean,    default=False),
    Column("credited_at",      Date,       nullable=True),
    Column("source",           String(20), default="yfinance"),
    Column("created_at",       DateTime(timezone=True)),
    UniqueConstraint("symbol", "ex_date", name="uq_dividend_ledger"),
)

adjusted_prices = Table(
    "adjusted_prices", metadata,
    Column("id",          _PK,        primary_key=True),
    Column("symbol",      String(20), ForeignKey("equities.symbol"), nullable=False),
    Column("trade_date",  Date,       nullable=False),
    Column("open_adj",    Numeric(14, 4)),
    Column("high_adj",    Numeric(14, 4)),
    Column("low_adj",     Numeric(14, 4)),
    Column("close_adj",   Numeric(14, 4)),
    Column("volume_adj",  BigInteger),
    Column("adj_factor",  Numeric(14, 8), default=1.0),
    Column("version",     Integer,         default=1),
    Column("computed_at", DateTime(timezone=True)),
    UniqueConstraint("symbol", "trade_date", "version", name="uq_adj_prices"),
)

log_features = Table(
    "log_features", metadata,
    Column("id",             _PK,        primary_key=True),
    Column("symbol",         String(20), ForeignKey("equities.symbol"), nullable=False),
    Column("trade_date",     Date,       nullable=False),
    Column("log_market_cap", Numeric(18, 8), nullable=True),
    Column("log_adtv",       Numeric(18, 8), nullable=True),
    Column("log_volume",     Numeric(18, 8), nullable=True),
    Column("version",        Integer,         default=1),
    Column("computed_at",    DateTime(timezone=True)),
    UniqueConstraint("symbol", "trade_date", "version", name="uq_log_features"),
)

macro_data = Table(
    "macro_data", metadata,
    Column("id",           _PK,        primary_key=True),
    Column("ticker",       String(30), nullable=False),   # ^NSEI, USDINR=X, etc.
    Column("trade_date",   Date,       nullable=False),
    Column("close",        Numeric(14, 4)),
    Column("daily_return", Numeric(14, 8), nullable=True),
    Column("source",       String(20), default="yfinance"),
    Column("ingested_at",  DateTime(timezone=True)),
    UniqueConstraint("ticker", "trade_date", name="uq_macro_data"),
)

ovb_results = Table(
    "ovb_results", metadata,
    Column("id",          _PK,        primary_key=True),
    Column("symbol",      String(20), ForeignKey("equities.symbol"), nullable=False),
    Column("window_end",  Date,       nullable=False),
    Column("window_days", Integer,    default=252),
    Column("beta_short",  Numeric(12, 6), nullable=True),
    Column("beta_long",   Numeric(12, 6), nullable=True),
    Column("ovb",         Numeric(12, 6), nullable=True),
    Column("flagged",     Boolean,         default=False),
    Column("regime",      String(20),      nullable=True),  # bull|bear|sideways
    Column("computed_at", DateTime(timezone=True)),
    UniqueConstraint("symbol", "window_end", "window_days", name="uq_ovb_results"),
)

backtest_runs = Table(
    "backtest_runs", metadata,
    Column("id",             _PK,        primary_key=True),
    Column("run_date",       Date,       nullable=False),
    Column("strategy",       String(10), nullable=False),   # A | B
    Column("ir",             Numeric(10, 4), nullable=True),
    Column("max_dd",         Numeric(10, 4), nullable=True),
    Column("max_dd_days",    Integer,         nullable=True),
    Column("sharpe_30d",     Numeric(10, 4), nullable=True),
    Column("alpha_vs_nifty", Numeric(10, 4), nullable=True),
    Column("n_days",         Integer,         nullable=True),
    Column("nav_json",       Text,            nullable=True),
    Column("computed_at",    DateTime(timezone=True)),
    UniqueConstraint("run_date", "strategy", name="uq_backtest_runs"),
)

fundamentals = Table(
    "fundamentals", metadata,
    Column("id",            _PK,        primary_key=True),
    Column("symbol",        String(20), ForeignKey("equities.symbol"), nullable=False),
    Column("trade_date",    Date,       nullable=False),
    Column("roe",           Numeric(10, 6), nullable=True),  # return on equity (fraction)
    Column("de_ratio",      Numeric(10, 4), nullable=True),  # debt-to-equity
    Column("pe_ratio",      Numeric(10, 4), nullable=True),  # trailing P/E
    Column("fcf_yield",     Numeric(10, 6), nullable=True),  # free cash flow / market cap
    Column("promoter_pct",  Numeric(8,  4), nullable=True),  # insider/promoter holding %
    Column("eps_growth_5y", Numeric(10, 6), nullable=True),  # 5yr EPS CAGR (proxy via yfinance)
    Column("fetched_at",    DateTime(timezone=True)),
    UniqueConstraint("symbol", "trade_date", name="uq_fundamentals"),
)

pipeline_runs = Table(
    "pipeline_runs", metadata,
    Column("id",             _PK,        primary_key=True),
    Column("stage",          String(50), nullable=False),
    Column("status",         String(20), nullable=False),
    Column("started_at",     DateTime(timezone=True), nullable=True),
    Column("completed_at",   DateTime(timezone=True), nullable=True),
    Column("rows_processed", Integer,    default=0),
    Column("message",        Text,       nullable=True),
    Column("error_text",     Text,       nullable=True),
)

capital_ledger_entries = Table(
    "capital_ledger_entries", metadata,
    Column("id",         _PK,          primary_key=True),
    Column("event_type", String(20),   nullable=False),  # seed | topup | withdrawal
    Column("amount",     Numeric(14, 4), nullable=False),
    Column("notes",      Text,          nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=True),
)

order_log = Table(
    "order_log", metadata,
    Column("id",               _PK,          primary_key=True),
    Column("strategy",         String(5),    nullable=False),   # A | B
    Column("symbol",           String(20),   nullable=False),
    Column("qty",              Integer,      nullable=False),
    Column("transaction_type", String(10),   nullable=False),   # BUY | SELL
    Column("product",          String(10),   nullable=False),   # CNC | MIS | NRML
    Column("order_id",         String(50),   nullable=True),    # broker or paper order ID
    Column("routed_to",        String(20),   nullable=False),   # live_broker | paper_matcher
    Column("status",           String(20),   nullable=False),   # OPEN | FILLED | REJECTED
    Column("fill_price",       Numeric(14, 4), nullable=True),
    Column("tag",              String(50),   nullable=True),
    Column("error",            Text,         nullable=True),
    Column("timestamp",        DateTime(timezone=True), nullable=True),
)

strategy_e_positions = Table(
    "strategy_e_positions", metadata,
    Column("id",             _PK,          primary_key=True),
    Column("pair_id",        String(40),   nullable=False),    # e.g. "JINDALSTEL_TATASTEEL"
    Column("side",           String(20),   nullable=False),    # LONG_A_SHORT_B | SHORT_A_LONG_B
    Column("entry_date",     Date,         nullable=False),
    Column("entry_spread",   Numeric(18, 6), nullable=True),
    Column("entry_z",        Numeric(10, 6), nullable=True),
    Column("current_z",      Numeric(10, 6), nullable=True),
    Column("unrealised_pnl", Numeric(14, 4), nullable=True),
    Column("status",         String(20),   nullable=False, default="open"),  # open | closed
    Column("exit_date",      Date,         nullable=True),
    Column("exit_reason",    String(50),   nullable=True),    # exit_z | stop_z | time_stop
    Column("pnl_pct",        Numeric(10, 6), nullable=True),
    Column("notional",       Numeric(14, 4), nullable=True),
    Column("updated_at",     DateTime(timezone=True), nullable=True),
)

research_briefs = Table(
    "research_briefs", metadata,
    Column("id",             _PK,          primary_key=True),
    Column("symbol",         String(20),   ForeignKey("equities.symbol"), nullable=False),
    Column("brief_date",     Date,         nullable=False),
    Column("generated_at",   DateTime(timezone=True)),
    Column("summary",        Text),
    Column("bull_case",      Text),
    Column("bear_case",      Text),
    Column("risk_flags",     Text),        # stored as JSON string
    Column("thesis_status",  String(20),   nullable=False, default="new"),  # intact | weakening | broken | new
    Column("confidence",     Integer),     # 1-5
    Column("sources_used",   Text),        # stored as JSON string
    Column("raw_model_output", Text),      # stored as raw JSON string
    Column("human_rating",   String(20),   nullable=False, default="unrated"),  # useful | noise | wrong | unrated
    UniqueConstraint("symbol", "brief_date", name="uq_research_briefs"),
)

research_brief_runs = Table(
    "research_brief_runs", metadata,
    Column("id",                _PK,        primary_key=True),
    Column("run_date",          Date,       nullable=False),
    Column("start_time",        DateTime(timezone=True)),
    Column("end_time",          DateTime(timezone=True)),
    Column("symbols_processed", Integer,    default=0),
    Column("symbols_failed",    Integer,    default=0),
    Column("estimated_tokens",  Integer,    default=0),
    Column("errors",            Text),
    UniqueConstraint("run_date", name="uq_research_brief_runs"),
)


brahma_extractions = Table(
    "brahma_extractions", metadata,
    Column("id",                    _PK,          primary_key=True),
    Column("symbol",                String(20),   ForeignKey("equities.symbol"), nullable=False),
    Column("filing_date",           Date,         nullable=False),
    Column("filing_name",           String(200),  nullable=False),
    Column("datacenter_exposure",   Boolean,      default=False),
    Column("capacity_mw_announced", Integer,      default=0),
    Column("order_book_cr",         Numeric(14, 4), default=0.0),
    Column("bottleneck_category",   String(50),   nullable=True),  # Power | Transmission | Cooling | Land | None
    Column("confidence_score",      Numeric(6, 4),  default=0.0),
    Column("infrastructure_score",  Numeric(14, 4), default=0.0),
    Column("hype_risk",             Boolean,      default=False),
    Column("text_evidence",         Text,         nullable=True),
    Column("extracted_at",          DateTime(timezone=True)),
    UniqueConstraint("symbol", "filing_date", "filing_name", name="uq_brahma_extractions"),
)

