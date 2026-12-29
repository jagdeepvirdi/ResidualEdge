"""Equity data cleanup — remove stale, corrupted and delisted entries; fix yf_symbols

Revision ID: 005
Revises: 004
Create Date: 2026-06-29

Actions
-------
DELETE (3)   — symbols with spaces (invalid PK) or unresolvable NSE tickers:
               "LEMON TREE", "THOMAS COOK", "RESTAURANTS"

INACTIVE (17) — merged into successor, renamed, or not exchange-listed:
  Merged       ADANITRANS (→ ADANIENSOL), TV18BRDCST (→ NW18), GULFOILCORP (delisted)
  Renamed      KALPATPOWR (→ KPIL), MCDOWELL-N (→ UNITDSPR), NIPPONLIFE (→ NIPPONLAMF),
               GMRINFRA (→ GMRAIRPORT), CAMLIN (→ KOKUYOCMLN)
  Not on NSE   GREENKO (private), IFFCO (cooperative), MAKEMYTRIP (NASDAQ only),
               TPDDL (unlisted Tata Power subsidiary)
  Bad symbol   AARTI (→ AARTIIND / AARTIDRUGS), APL (ambiguous vs APLAPOLLO),
               DXGEAR (unrecognised), FINOLEX (ambiguous → FINPIPE / FINCABLES),
               MSTEEL (unrecognised)

FIX yf_symbol (16) — valid companies whose Yahoo Finance ticker differs from NSE symbol:
  EIH → EIHOTEL.NS            IHCL → INDHOTEL.NS
  INFOEDGE → NAUKRI.NS        IPCA → IPCALAB.NS
  MAHINDHOLIDAY → MHRIL.NS    MAZAGON → MAZDOCK.NS
  MTAR → MTARTECH.NS          NAVINFLUO → NAVINFLUOR.NS
  PRAJ → PRAJIND.NS           SKF → SKFINDIA.NS
  SOMANYCER → SOMANYCERA.NS   SONATA → SONATSOFTW.NS
  TCIEXPRESS → TCIEXP.NS      UNITEDBRWR → UBL.NS
  VRL → VRLLOG.NS             ZENSAR → ZENSARTECH.NS

NO CHANGE (20) — active, yf_symbol already correct, just never ingested:
  AMARARAJA BAJAJHINDSG BIRLACORP BIRLASOFT DHAMPUR GATI ISEC JUBILANT KPIT LTFH
  LTIM MAHINDCIE NIIT SEQUENT STRIDES TATAMOTORS TVSMOTORS ULTRAMARINE VARUNBEV WELSPUNIND
"""

from typing import Sequence, Union

from alembic import op

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── 1. Delete corrupted / unresolvable symbols ─────────────────────────────
    op.execute(
        "DELETE FROM equities WHERE symbol IN ('LEMON TREE', 'THOMAS COOK', 'RESTAURANTS')"
    )

    # ── 2. Mark merged companies inactive ──────────────────────────────────────
    merged = [
        ("ADANITRANS", "2023-07-01", "Merged into Adani Energy Solutions (ADANIENSOL)"),
        (
            "TV18BRDCST",
            "2023-11-01",
            "Merged into Network18 Media & Investments (NW18)",
        ),
        (
            "GULFOILCORP",
            "2021-04-01",
            "Delisted; business absorbed by Gulf Oil Lubricants India (GULFOILLUB)",
        ),
    ]
    for sym, delist_date, reason in merged:
        op.execute(f"""
            UPDATE equities
            SET is_active = FALSE,
                delisting_date   = '{delist_date}',
                delisting_reason = '{reason}'
            WHERE symbol = '{sym}'
        """)

    # ── 3. Mark renamed companies inactive (successor NSE ticker noted) ────────
    renamed = [
        (
            "KALPATPOWR",
            "2022-09-01",
            "Renamed; successor NSE symbol KPIL (Kalpataru Projects International)",
        ),
        (
            "MCDOWELL-N",
            "2023-03-01",
            "Renamed; successor NSE symbol UNITDSPR (United Spirits Ltd)",
        ),
        (
            "NIPPONLIFE",
            "2022-10-01",
            "Renamed; successor NSE symbol NIPPONLAMF (Nippon Life India AMC)",
        ),
        (
            "GMRINFRA",
            "2023-04-01",
            "Restructured; successor NSE symbol GMRAIRPORT (GMR Airports Infrastructure)",
        ),
        (
            "CAMLIN",
            "2019-01-01",
            "Renamed Kokuyo Camlin; successor NSE symbol KOKUYOCMLN",
        ),
    ]
    for sym, delist_date, reason in renamed:
        op.execute(f"""
            UPDATE equities
            SET is_active = FALSE,
                delisting_date   = '{delist_date}',
                delisting_reason = '{reason}'
            WHERE symbol = '{sym}'
        """)

    # ── 4. Mark companies not listed on NSE/BSE inactive ──────────────────────
    not_listed = [
        ("GREENKO", "Private company (Greenko Energies Pvt Ltd); not exchange-listed"),
        ("IFFCO", "Cooperative society; not listed on NSE/BSE"),
        ("MAKEMYTRIP", "Listed on NASDAQ (MMYT) only; not on NSE/BSE"),
        ("TPDDL", "Unlisted subsidiary of Tata Power; not exchange-listed"),
    ]
    for sym, reason in not_listed:
        op.execute(f"""
            UPDATE equities
            SET is_active = FALSE,
                delisting_reason = '{reason}'
            WHERE symbol = '{sym}'
        """)

    # ── 5. Mark ambiguous / unresolvable NSE symbols inactive ─────────────────
    bad_symbols = [
        (
            "AARTI",
            "Invalid NSE symbol; Aarti Industries = AARTIIND, Aarti Drugs = AARTIDRUGS",
        ),
        ("APL", "Ambiguous symbol; APL Apollo Tubes already tracked as APLAPOLLO"),
        ("DXGEAR", "Unrecognised NSE symbol; no matching listed company found"),
        (
            "FINOLEX",
            "Ambiguous symbol; Finolex Industries = FINPIPE, Finolex Cables = FINCABLES",
        ),
        ("MSTEEL", "Unrecognised NSE symbol; no matching listed company found"),
    ]
    for sym, reason in bad_symbols:
        op.execute(f"""
            UPDATE equities
            SET is_active = FALSE,
                delisting_reason = '{reason}'
            WHERE symbol = '{sym}'
        """)

    # ── 6. Fix yf_symbol for valid companies with wrong Yahoo Finance ticker ───
    yf_fixes = [
        ("EIH", "EIHOTEL.NS"),
        ("IHCL", "INDHOTEL.NS"),
        ("INFOEDGE", "NAUKRI.NS"),
        ("IPCA", "IPCALAB.NS"),
        ("MAHINDHOLIDAY", "MHRIL.NS"),
        ("MAZAGON", "MAZDOCK.NS"),
        ("MTAR", "MTARTECH.NS"),
        ("NAVINFLUO", "NAVINFLUOR.NS"),
        ("PRAJ", "PRAJIND.NS"),
        ("SKF", "SKFINDIA.NS"),
        ("SOMANYCER", "SOMANYCERA.NS"),
        ("SONATA", "SONATSOFTW.NS"),
        ("TCIEXPRESS", "TCIEXP.NS"),
        ("UNITEDBRWR", "UBL.NS"),
        ("VRL", "VRLLOG.NS"),
        ("ZENSAR", "ZENSARTECH.NS"),
    ]
    for sym, yf_sym in yf_fixes:
        op.execute(f"""
            UPDATE equities
            SET yf_symbol = '{yf_sym}'
            WHERE symbol = '{sym}'
        """)


def downgrade() -> None:
    # Restore is_active and clear delisting fields for de-activated rows
    reactivate = [
        "ADANITRANS",
        "TV18BRDCST",
        "GULFOILCORP",
        "KALPATPOWR",
        "MCDOWELL-N",
        "NIPPONLIFE",
        "GMRINFRA",
        "CAMLIN",
        "GREENKO",
        "IFFCO",
        "MAKEMYTRIP",
        "TPDDL",
        "AARTI",
        "APL",
        "DXGEAR",
        "FINOLEX",
        "MSTEEL",
    ]
    syms = ", ".join(f"'{s}'" for s in reactivate)
    op.execute(f"""
        UPDATE equities
        SET is_active = TRUE, delisting_date = NULL, delisting_reason = NULL
        WHERE symbol IN ({syms})
    """)

    # Restore original (wrong) yf_symbols
    yf_restore = [
        ("EIH", "EIH.NS"),
        ("IHCL", "IHCL.NS"),
        ("INFOEDGE", "INFOEDGE.NS"),
        ("IPCA", "IPCA.NS"),
        ("MAHINDHOLIDAY", "MAHINDHOLIDAY.NS"),
        ("MAZAGON", "MAZAGON.NS"),
        ("MTAR", "MTAR.NS"),
        ("NAVINFLUO", "NAVINFLUO.NS"),
        ("PRAJ", "PRAJ.NS"),
        ("SKF", "SKF.NS"),
        ("SOMANYCER", "SOMANYCER.NS"),
        ("SONATA", "SONATA.NS"),
        ("TCIEXPRESS", "TCIEXPRESS.NS"),
        ("UNITEDBRWR", "UNITEDBRWR.NS"),
        ("VRL", "VRL.NS"),
        ("ZENSAR", "ZENSAR.NS"),
    ]
    for sym, yf_sym in yf_restore:
        op.execute(f"UPDATE equities SET yf_symbol = '{yf_sym}' WHERE symbol = '{sym}'")

    # Cannot restore deleted rows in downgrade without their original data
