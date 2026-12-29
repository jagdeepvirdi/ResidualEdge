"""Retire tickers that NSE has renamed

Revision ID: 006
Revises: 005
Create Date: 2026-12-29

ZOMATO is now ETERNAL, LTIM is now LTM, and the original Tata Motors listing is
now TMPV (TMCV is a separate, new listing). The successors carry the history, so
the rows under the old symbols are duplicates. The equities record is kept,
inactive, so the old name can still be traced.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "006"
down_revision: Union[str, None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_RENAMED = {"ZOMATO": "ETERNAL", "LTIM": "LTM", "TATAMOTORS": "TMPV"}


def upgrade() -> None:
    for old, new in _RENAMED.items():
        op.execute(f"""
            UPDATE equities
            SET is_active = FALSE,
                yf_symbol = NULL,
                delisting_reason = 'Renamed; successor NSE symbol {new}'
            WHERE symbol = '{old}'
        """)
        for table in (
            "ohlcv_raw",
            "adjusted_prices",
            "corporate_actions",
            "fundamentals",
        ):
            op.execute(f"DELETE FROM {table} WHERE symbol = '{old}'")


def downgrade() -> None:
    raise NotImplementedError("Deleted duplicate rows are not restored")
