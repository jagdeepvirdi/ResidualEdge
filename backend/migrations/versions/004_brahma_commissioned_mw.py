"""Add capacity_mw_commissioned column to brahma_extractions (ACTION-021)

Revision ID: 004
Revises: a3f2c1d8e9b4
Create Date: 2026-06-22
"""

from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "a3f2c1d8e9b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "brahma_extractions",
        sa.Column(
            "capacity_mw_commissioned", sa.Integer(), nullable=True, server_default="0"
        ),
    )


def downgrade() -> None:
    op.drop_column("brahma_extractions", "capacity_mw_commissioned")
