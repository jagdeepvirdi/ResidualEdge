"""Initial schema — all tables from Phase 0–1 + Priority 1 (fundamentals)

Revision ID: 001
Revises: None
Create Date: 2026-06-19
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "equities",
        sa.Column("symbol",           sa.String(20),  primary_key=True),
        sa.Column("name",             sa.String(200), nullable=True),
        sa.Column("isin",             sa.String(12),  unique=True, nullable=True),
        sa.Column("sector",           sa.String(100), nullable=True),
        sa.Column("industry",         sa.String(100), nullable=True),
        sa.Column("listing_date",     sa.Date(),      nullable=True),
        sa.Column("delisting_date",   sa.Date(),      nullable=True),
        sa.Column("delisting_reason", sa.String(300), nullable=True),
        sa.Column("is_active",        sa.Boolean(),   nullable=True),
        sa.Column("yf_symbol",        sa.String(30),  nullable=True),
        sa.Column("created_at",       sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at",       sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "ohlcv_raw",
        sa.Column("id",          sa.Integer(), primary_key=True),
        sa.Column("symbol",      sa.String(20), sa.ForeignKey("equities.symbol"), nullable=False),
        sa.Column("trade_date",  sa.Date(), nullable=False),
        sa.Column("open",        sa.Numeric(14, 4), nullable=True),
        sa.Column("high",        sa.Numeric(14, 4), nullable=True),
        sa.Column("low",         sa.Numeric(14, 4), nullable=True),
        sa.Column("close",       sa.Numeric(14, 4), nullable=True),
        sa.Column("volume",      sa.BigInteger(), nullable=True),
        sa.Column("source",      sa.String(20), nullable=True),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("symbol", "trade_date", name="uq_ohlcv_raw"),
    )

    op.create_table(
        "corporate_actions",
        sa.Column("id",          sa.Integer(), primary_key=True),
        sa.Column("symbol",      sa.String(20), sa.ForeignKey("equities.symbol"), nullable=False),
        sa.Column("action_type", sa.String(20), nullable=False),
        sa.Column("ex_date",     sa.Date(), nullable=False),
        sa.Column("ratio",       sa.Numeric(12, 6), nullable=True),
        sa.Column("amount",      sa.Numeric(14, 4), nullable=True),
        sa.Column("record_date", sa.Date(), nullable=True),
        sa.Column("source",      sa.String(20), nullable=True),
        sa.Column("created_at",  sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("symbol", "action_type", "ex_date", name="uq_corp_action"),
    )

    op.create_table(
        "dividend_ledger",
        sa.Column("id",               sa.Integer(), primary_key=True),
        sa.Column("symbol",           sa.String(20), sa.ForeignKey("equities.symbol"), nullable=False),
        sa.Column("ex_date",          sa.Date(), nullable=False),
        sa.Column("record_date",      sa.Date(), nullable=True),
        sa.Column("payout_date",      sa.Date(), nullable=True),
        sa.Column("amount_per_share", sa.Numeric(14, 4), nullable=False),
        sa.Column("currency",         sa.String(5), nullable=True),
        sa.Column("cash_credited",    sa.Boolean(), nullable=True),
        sa.Column("credited_at",      sa.Date(), nullable=True),
        sa.Column("source",           sa.String(20), nullable=True),
        sa.Column("created_at",       sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("symbol", "ex_date", name="uq_dividend_ledger"),
    )

    op.create_table(
        "adjusted_prices",
        sa.Column("id",          sa.Integer(), primary_key=True),
        sa.Column("symbol",      sa.String(20), sa.ForeignKey("equities.symbol"), nullable=False),
        sa.Column("trade_date",  sa.Date(), nullable=False),
        sa.Column("open_adj",    sa.Numeric(14, 4), nullable=True),
        sa.Column("high_adj",    sa.Numeric(14, 4), nullable=True),
        sa.Column("low_adj",     sa.Numeric(14, 4), nullable=True),
        sa.Column("close_adj",   sa.Numeric(14, 4), nullable=True),
        sa.Column("volume_adj",  sa.BigInteger(), nullable=True),
        sa.Column("adj_factor",  sa.Numeric(14, 8), nullable=True),
        sa.Column("version",     sa.Integer(), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("symbol", "trade_date", "version", name="uq_adj_prices"),
    )

    op.create_table(
        "log_features",
        sa.Column("id",             sa.Integer(), primary_key=True),
        sa.Column("symbol",         sa.String(20), sa.ForeignKey("equities.symbol"), nullable=False),
        sa.Column("trade_date",     sa.Date(), nullable=False),
        sa.Column("log_market_cap", sa.Numeric(18, 8), nullable=True),
        sa.Column("log_adtv",       sa.Numeric(18, 8), nullable=True),
        sa.Column("log_volume",     sa.Numeric(18, 8), nullable=True),
        sa.Column("version",        sa.Integer(), nullable=True),
        sa.Column("computed_at",    sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("symbol", "trade_date", "version", name="uq_log_features"),
    )

    op.create_table(
        "macro_data",
        sa.Column("id",           sa.Integer(), primary_key=True),
        sa.Column("ticker",       sa.String(30), nullable=False),
        sa.Column("trade_date",   sa.Date(), nullable=False),
        sa.Column("close",        sa.Numeric(14, 4), nullable=True),
        sa.Column("daily_return", sa.Numeric(14, 8), nullable=True),
        sa.Column("source",       sa.String(20), nullable=True),
        sa.Column("ingested_at",  sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("ticker", "trade_date", name="uq_macro_data"),
    )

    op.create_table(
        "ovb_results",
        sa.Column("id",          sa.Integer(), primary_key=True),
        sa.Column("symbol",      sa.String(20), sa.ForeignKey("equities.symbol"), nullable=False),
        sa.Column("window_end",  sa.Date(), nullable=False),
        sa.Column("window_days", sa.Integer(), nullable=True),
        sa.Column("beta_short",  sa.Numeric(12, 6), nullable=True),
        sa.Column("beta_long",   sa.Numeric(12, 6), nullable=True),
        sa.Column("ovb",         sa.Numeric(12, 6), nullable=True),
        sa.Column("flagged",     sa.Boolean(), nullable=True),
        sa.Column("regime",      sa.String(20), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("symbol", "window_end", "window_days", name="uq_ovb_results"),
    )

    op.create_table(
        "fundamentals",
        sa.Column("id",            sa.Integer(), primary_key=True),
        sa.Column("symbol",        sa.String(20), sa.ForeignKey("equities.symbol"), nullable=False),
        sa.Column("trade_date",    sa.Date(), nullable=False),
        sa.Column("roe",           sa.Numeric(10, 6), nullable=True),
        sa.Column("de_ratio",      sa.Numeric(10, 4), nullable=True),
        sa.Column("pe_ratio",      sa.Numeric(10, 4), nullable=True),
        sa.Column("fcf_yield",     sa.Numeric(10, 6), nullable=True),
        sa.Column("promoter_pct",  sa.Numeric(8,  4), nullable=True),
        sa.Column("eps_growth_5y", sa.Numeric(10, 6), nullable=True),
        sa.Column("fetched_at",    sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("symbol", "trade_date", name="uq_fundamentals"),
    )

    op.create_table(
        "backtest_runs",
        sa.Column("id",             sa.Integer(), primary_key=True),
        sa.Column("run_date",       sa.Date(), nullable=False),
        sa.Column("strategy",       sa.String(10), nullable=False),
        sa.Column("ir",             sa.Numeric(10, 4), nullable=True),
        sa.Column("max_dd",         sa.Numeric(10, 4), nullable=True),
        sa.Column("max_dd_days",    sa.Integer(), nullable=True),
        sa.Column("sharpe_30d",     sa.Numeric(10, 4), nullable=True),
        sa.Column("alpha_vs_nifty", sa.Numeric(10, 4), nullable=True),
        sa.Column("n_days",         sa.Integer(), nullable=True),
        sa.Column("nav_json",       sa.Text(), nullable=True),
        sa.Column("computed_at",    sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("run_date", "strategy", name="uq_backtest_runs"),
    )

    op.create_table(
        "pipeline_runs",
        sa.Column("id",             sa.Integer(), primary_key=True),
        sa.Column("stage",          sa.String(50), nullable=False),
        sa.Column("status",         sa.String(20), nullable=False),
        sa.Column("started_at",     sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at",   sa.DateTime(timezone=True), nullable=True),
        sa.Column("rows_processed", sa.Integer(), nullable=True),
        sa.Column("message",        sa.Text(), nullable=True),
        sa.Column("error_text",     sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("pipeline_runs")
    op.drop_table("backtest_runs")
    op.drop_table("fundamentals")
    op.drop_table("ovb_results")
    op.drop_table("macro_data")
    op.drop_table("log_features")
    op.drop_table("adjusted_prices")
    op.drop_table("dividend_ledger")
    op.drop_table("corporate_actions")
    op.drop_table("ohlcv_raw")
    op.drop_table("equities")
