"""Fix wrong tickers, dead symbols and two wrong delistings

Revision ID: 007
Revises: 006
Create Date: 2026-12-29

Replaced tickers lose their price rows: the successor carries the same company,
and some old rows came from a wrong BSE code. Dead symbols keep their history so
backtests can still include them.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_REPLACED = {
    "TVSMOTORS": "TVSMOTOR",
    "LTFH": "LTF",
    "MAHINDCIE": "CIEINDIA",
    "BIRLACORP": "BIRLACORPN",
    "SEQUENT": "VIYASH",
    "THOMAS COOK": "THOMASCOOK",
    "LEMON TREE": "LEMONTREE",
}
# Successors that may not have an equities record yet.
_NEW = ("BIRLACORPN", "VIYASH")
_DEAD = {
    "RESTAURANTS": "Not an NSE symbol",
    "GSPL": "No prices since 2026-05-11",
    "JBCHEPHARM": "No prices since 2026-07-16",
}
# Listed and trading, but recorded as delisted.
_TRADING = ("SUZLON", "JPPOWER")


def upgrade() -> None:
    for sym in _NEW:
        op.execute(f"""
            INSERT INTO equities (symbol, name, yf_symbol, is_active)
            VALUES ('{sym}', '{sym}', '{sym}.NS', TRUE)
            ON CONFLICT (symbol) DO NOTHING
        """)

    for old, new in _REPLACED.items():
        op.execute(f"""
            UPDATE equities
            SET is_active = FALSE,
                yf_symbol = NULL,
                delisting_reason = 'Replaced by NSE symbol {new}'
            WHERE symbol = '{old}'
        """)
        for table in (
            "ohlcv_raw",
            "adjusted_prices",
            "corporate_actions",
            "fundamentals",
        ):
            op.execute(f"DELETE FROM {table} WHERE symbol = '{old}'")

    for sym, reason in _DEAD.items():
        op.execute(f"""
            UPDATE equities
            SET is_active = FALSE,
                yf_symbol = NULL,
                delisting_reason = '{reason}'
            WHERE symbol = '{sym}'
        """)

    for sym in _TRADING:
        op.execute(f"""
            UPDATE equities
            SET is_active = TRUE,
                delisting_date = NULL,
                delisting_reason = NULL
            WHERE symbol = '{sym}'
        """)


def downgrade() -> None:
    raise NotImplementedError("Deleted rows are not restored")
