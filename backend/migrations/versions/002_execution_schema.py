"""Execution schema — capital_ledger_entries and order_log tables

Revision ID: 002
Revises: 001
Create Date: 2026-06-19
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "capital_ledger_entries",
        sa.Column("id",         sa.Integer(), primary_key=True),
        sa.Column("event_type", sa.String(20),  nullable=False),   # seed | topup | withdrawal
        sa.Column("amount",     sa.Numeric(14, 4), nullable=False),
        sa.Column("notes",      sa.Text(),       nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "order_log",
        sa.Column("id",               sa.Integer(), primary_key=True),
        sa.Column("strategy",         sa.String(5),   nullable=False),   # A | B
        sa.Column("symbol",           sa.String(20),  nullable=False),
        sa.Column("qty",              sa.Integer(),   nullable=False),
        sa.Column("transaction_type", sa.String(10),  nullable=False),   # BUY | SELL
        sa.Column("product",          sa.String(10),  nullable=False),   # CNC | MIS | NRML
        sa.Column("order_id",         sa.String(50),  nullable=True),    # broker order ID
        sa.Column("routed_to",        sa.String(20),  nullable=False),   # live_broker | paper_matcher
        sa.Column("status",           sa.String(20),  nullable=False),   # OPEN | FILLED | REJECTED
        sa.Column("fill_price",       sa.Numeric(14, 4), nullable=True),
        sa.Column("tag",              sa.String(50),  nullable=True),
        sa.Column("error",            sa.Text(),      nullable=True),
        sa.Column("timestamp",        sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("order_log")
    op.drop_table("capital_ledger_entries")
