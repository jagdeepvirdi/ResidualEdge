"""add research briefs and runs tables

Revision ID: 89e85cdfeb9b
Revises: 1c4933690a6c
Create Date: 2026-06-20 00:38:46.549680

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '89e85cdfeb9b'
down_revision: Union[str, None] = '1c4933690a6c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "research_briefs",
        sa.Column("id",             sa.Integer(),   primary_key=True),
        sa.Column("symbol",         sa.String(length=20), nullable=False),
        sa.Column("brief_date",     sa.Date(),      nullable=False),
        sa.Column("generated_at",   sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary",        sa.Text(),      nullable=True),
        sa.Column("bull_case",      sa.Text(),      nullable=True),
        sa.Column("bear_case",      sa.Text(),      nullable=True),
        sa.Column("risk_flags",     sa.Text(),      nullable=True),
        sa.Column("thesis_status",  sa.String(length=20), nullable=False, server_default="new"),
        sa.Column("confidence",     sa.Integer(),   nullable=True),
        sa.Column("sources_used",   sa.Text(),      nullable=True),
        sa.Column("raw_model_output", sa.Text(),    nullable=True),
        sa.Column("human_rating",   sa.String(length=20), nullable=False, server_default="unrated"),
        sa.ForeignKeyConstraint(["symbol"], ["equities.symbol"]),
        sa.UniqueConstraint("symbol", "brief_date", name="uq_research_briefs")
    )

    op.create_table(
        "research_brief_runs",
        sa.Column("id",                sa.Integer(),   primary_key=True),
        sa.Column("run_date",          sa.Date(),      nullable=False),
        sa.Column("start_time",        sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_time",          sa.DateTime(timezone=True), nullable=True),
        sa.Column("symbols_processed", sa.Integer(),   server_default="0", nullable=False),
        sa.Column("symbols_failed",    sa.Integer(),   server_default="0", nullable=False),
        sa.Column("estimated_tokens",  sa.Integer(),   server_default="0", nullable=False),
        sa.Column("errors",            sa.Text(),      nullable=True),
        sa.UniqueConstraint("run_date", name="uq_research_brief_runs")
    )


def downgrade() -> None:
    op.drop_table("research_brief_runs")
    op.drop_table("research_briefs")

