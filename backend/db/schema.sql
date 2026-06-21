-- ResidualEdge — PostgreSQL DDL reference
-- Auto-generated from db/models.py; run init_db() in Python to create tables.

CREATE TABLE IF NOT EXISTS equities (
    symbol           VARCHAR(20)  PRIMARY KEY,
    name             VARCHAR(200),
    isin             VARCHAR(12)  UNIQUE,
    sector           VARCHAR(100),
    industry         VARCHAR(100),
    listing_date     DATE,
    delisting_date   DATE,
    delisting_reason VARCHAR(300),
    is_active        BOOLEAN      DEFAULT TRUE,
    yf_symbol        VARCHAR(30),
    created_at       TIMESTAMPTZ,
    updated_at       TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS ohlcv_raw (
    id           BIGSERIAL PRIMARY KEY,
    symbol       VARCHAR(20) REFERENCES equities(symbol) NOT NULL,
    trade_date   DATE        NOT NULL,
    open         NUMERIC(14,4),
    high         NUMERIC(14,4),
    low          NUMERIC(14,4),
    close        NUMERIC(14,4),
    volume       BIGINT,
    source       VARCHAR(20) DEFAULT 'yfinance',
    ingested_at  TIMESTAMPTZ,
    CONSTRAINT uq_ohlcv_raw UNIQUE (symbol, trade_date)
);

CREATE TABLE IF NOT EXISTS corporate_actions (
    id           BIGSERIAL PRIMARY KEY,
    symbol       VARCHAR(20) REFERENCES equities(symbol) NOT NULL,
    action_type  VARCHAR(20) NOT NULL,   -- split | bonus | rights | dividend
    ex_date      DATE        NOT NULL,
    ratio        NUMERIC(12,6),          -- split/bonus: new_shares/old_shares
    amount       NUMERIC(14,4),          -- dividend: per-share INR
    record_date  DATE,
    source       VARCHAR(20) DEFAULT 'yfinance',
    created_at   TIMESTAMPTZ,
    CONSTRAINT uq_corp_action UNIQUE (symbol, action_type, ex_date)
);

CREATE TABLE IF NOT EXISTS dividend_ledger (
    id               BIGSERIAL PRIMARY KEY,
    symbol           VARCHAR(20) REFERENCES equities(symbol) NOT NULL,
    ex_date          DATE        NOT NULL,
    record_date      DATE,
    payout_date      DATE,
    amount_per_share NUMERIC(14,4) NOT NULL,
    currency         VARCHAR(5)  DEFAULT 'INR',
    cash_credited    BOOLEAN     DEFAULT FALSE,
    credited_at      DATE,
    source           VARCHAR(20) DEFAULT 'yfinance',
    created_at       TIMESTAMPTZ,
    CONSTRAINT uq_dividend_ledger UNIQUE (symbol, ex_date)
);

CREATE TABLE IF NOT EXISTS adjusted_prices (
    id           BIGSERIAL PRIMARY KEY,
    symbol       VARCHAR(20) REFERENCES equities(symbol) NOT NULL,
    trade_date   DATE        NOT NULL,
    open_adj     NUMERIC(14,4),
    high_adj     NUMERIC(14,4),
    low_adj      NUMERIC(14,4),
    close_adj    NUMERIC(14,4),
    volume_adj   BIGINT,
    adj_factor   NUMERIC(14,8) DEFAULT 1.0,
    version      INTEGER       DEFAULT 1,
    computed_at  TIMESTAMPTZ,
    CONSTRAINT uq_adj_prices UNIQUE (symbol, trade_date, version)
);

CREATE TABLE IF NOT EXISTS log_features (
    id             BIGSERIAL PRIMARY KEY,
    symbol         VARCHAR(20) REFERENCES equities(symbol) NOT NULL,
    trade_date     DATE        NOT NULL,
    log_market_cap NUMERIC(18,8),
    log_adtv       NUMERIC(18,8),
    log_volume     NUMERIC(18,8),
    version        INTEGER     DEFAULT 1,
    computed_at    TIMESTAMPTZ,
    CONSTRAINT uq_log_features UNIQUE (symbol, trade_date, version)
);

CREATE TABLE IF NOT EXISTS macro_data (
    id           BIGSERIAL PRIMARY KEY,
    ticker       VARCHAR(30) NOT NULL,   -- ^NSEI, USDINR=X, ^INDIAVIX, etc.
    trade_date   DATE        NOT NULL,
    close        NUMERIC(14,4),
    daily_return NUMERIC(14,8),
    source       VARCHAR(20) DEFAULT 'yfinance',
    ingested_at  TIMESTAMPTZ,
    CONSTRAINT uq_macro_data UNIQUE (ticker, trade_date)
);

CREATE TABLE IF NOT EXISTS ovb_results (
    id           BIGSERIAL PRIMARY KEY,
    symbol       VARCHAR(20) REFERENCES equities(symbol) NOT NULL,
    window_end   DATE        NOT NULL,
    window_days  INTEGER     DEFAULT 252,
    beta_short   NUMERIC(12,6),
    beta_long    NUMERIC(12,6),
    ovb          NUMERIC(12,6),          -- OVB = beta_short - beta_long
    flagged      BOOLEAN     DEFAULT FALSE,
    regime       VARCHAR(20),            -- bull | bear | sideways
    computed_at  TIMESTAMPTZ,
    CONSTRAINT uq_ovb_results UNIQUE (symbol, window_end, window_days)
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id             BIGSERIAL PRIMARY KEY,
    stage          VARCHAR(50) NOT NULL,
    status         VARCHAR(20) NOT NULL,
    started_at     TIMESTAMPTZ,
    completed_at   TIMESTAMPTZ,
    rows_processed INTEGER     DEFAULT 0,
    message        TEXT,
    error_text     TEXT
);
