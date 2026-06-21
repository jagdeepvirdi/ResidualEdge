"""add_extended_fundamentals_columns

Revision ID: a3f2c1d8e9b4
Revises: fb91ba8dd16c
Create Date: 2026-06-21 00:00:00.000000

Adds market_cap, price_to_book, dividend_yield, revenue_growth, net_margin,
ebitda_margin, week52_high, week52_low, beta_1y to the fundamentals table.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a3f2c1d8e9b4"
down_revision: Union[str, None] = "fb91ba8dd16c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "fundamentals", sa.Column("market_cap", sa.Numeric(20, 0), nullable=True)
    )
    op.add_column(
        "fundamentals", sa.Column("price_to_book", sa.Numeric(10, 4), nullable=True)
    )
    op.add_column(
        "fundamentals", sa.Column("dividend_yield", sa.Numeric(10, 6), nullable=True)
    )
    op.add_column(
        "fundamentals", sa.Column("revenue_growth", sa.Numeric(10, 6), nullable=True)
    )
    op.add_column(
        "fundamentals", sa.Column("net_margin", sa.Numeric(10, 6), nullable=True)
    )
    op.add_column(
        "fundamentals", sa.Column("ebitda_margin", sa.Numeric(10, 6), nullable=True)
    )
    op.add_column(
        "fundamentals", sa.Column("week52_high", sa.Numeric(14, 4), nullable=True)
    )
    op.add_column(
        "fundamentals", sa.Column("week52_low", sa.Numeric(14, 4), nullable=True)
    )
    op.add_column("fundamentals", sa.Column("beta_1y", sa.Numeric(8, 4), nullable=True))


def downgrade() -> None:
    op.drop_column("fundamentals", "beta_1y")
    op.drop_column("fundamentals", "week52_low")
    op.drop_column("fundamentals", "week52_high")
    op.drop_column("fundamentals", "ebitda_margin")
    op.drop_column("fundamentals", "net_margin")
    op.drop_column("fundamentals", "revenue_growth")
    op.drop_column("fundamentals", "dividend_yield")
    op.drop_column("fundamentals", "price_to_book")
    op.drop_column("fundamentals", "market_cap")
