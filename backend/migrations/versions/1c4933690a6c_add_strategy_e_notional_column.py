"""add strategy e notional column

Revision ID: 1c4933690a6c
Revises: 003
Create Date: 2026-06-20 00:34:08.437363

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1c4933690a6c'
down_revision: Union[str, None] = '003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("strategy_e_positions", sa.Column("notional", sa.Numeric(precision=14, scale=4), nullable=True))


def downgrade() -> None:
    op.drop_column("strategy_e_positions", "notional")

