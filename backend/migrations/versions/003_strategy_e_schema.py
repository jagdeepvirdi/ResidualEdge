"""Strategy E positions schema

Revision ID: 003
Revises: 002
Create Date: 2026-06-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "strategy_e_positions",
        sa.Column("id",             sa.Integer(),   primary_key=True),
        sa.Column("pair_id",        sa.String(40),  nullable=False),
        sa.Column("side",           sa.String(20),  nullable=False),
        sa.Column("entry_date",     sa.Date(),      nullable=False),
        sa.Column("entry_spread",   sa.Numeric(18, 6), nullable=True),
        sa.Column("entry_z",        sa.Numeric(10, 6), nullable=True),
        sa.Column("current_z",      sa.Numeric(10, 6), nullable=True),
        sa.Column("unrealised_pnl", sa.Numeric(14, 4), nullable=True),
        sa.Column("status",         sa.String(20),  nullable=False, server_default="open"),
        sa.Column("exit_date",      sa.Date(),      nullable=True),
        sa.Column("exit_reason",    sa.String(50),  nullable=True),
        sa.Column("pnl_pct",        sa.Numeric(10, 6), nullable=True),
        sa.Column("updated_at",     sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("strategy_e_positions")
