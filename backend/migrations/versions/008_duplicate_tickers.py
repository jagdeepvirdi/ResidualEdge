"""Retire 13 second tickers for companies already held under their NSE symbol

Revision ID: 008
Revises: 007
Create Date: 2026-12-29

Each pair shared one Yahoo symbol, so the price rows were copies. The ticker on
the Nifty 500 list is kept.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "008"
down_revision: Union[str, None] = "007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DUPLICATES = {
    "BIRLASOFT": "BSOFT",
    "EIH": "EIHOTEL",
    "IHCL": "INDHOTEL",
    "INFOEDGE": "NAUKRI",
    "IPCA": "IPCALAB",
    "JUBILANT": "JUBLPHARMA",
    "KPIT": "KPITTECH",
    "MAZAGON": "MAZDOCK",
    "NAVINFLUO": "NAVINFLUOR",
    "SONATA": "SONATSOFTW",
    "UNITEDBRWR": "UBL",
    "VARUNBEV": "VBL",
    "ZENSAR": "ZENSARTECH",
}
_TABLES = (
    "ohlcv_raw",
    "adjusted_prices",
    "corporate_actions",
    "dividend_ledger",
    "fundamentals",
)


def upgrade() -> None:
    for old, new in _DUPLICATES.items():
        op.execute(f"""
            UPDATE equities
            SET is_active = FALSE,
                yf_symbol = NULL,
                delisting_reason = 'Duplicate of NSE symbol {new}'
            WHERE symbol = '{old}'
        """)
        for table in _TABLES:
            op.execute(f"DELETE FROM {table} WHERE symbol = '{old}'")


def downgrade() -> None:
    raise NotImplementedError("Deleted rows are not restored")
