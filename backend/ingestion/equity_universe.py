"""
NSE equity universe loader.

Priority: data/equity_universe.csv + data/delisted_equities.csv
Fallback:  hardcoded sample list (50 active + 8 known delisted)

Upserts into the equities table, preserving delisting metadata.
Delisted symbols are included deliberately to mitigate survivorship bias.
"""
import logging
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from db.connection import get_engine
from db.models import equities
from db.upsert import upsert_rows

log = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent.parent / "data"

_SAMPLE_ACTIVE: list[dict] = [
    {"symbol": "RELIANCE",   "name": "Reliance Industries Ltd",             "sector": "Energy",      "yf_symbol": "RELIANCE.NS"},
    {"symbol": "INFY",       "name": "Infosys Ltd",                         "sector": "IT",          "yf_symbol": "INFY.NS"},
    {"symbol": "TCS",        "name": "Tata Consultancy Services Ltd",       "sector": "IT",          "yf_symbol": "TCS.NS"},
    {"symbol": "HDFCBANK",   "name": "HDFC Bank Ltd",                       "sector": "Financials",  "yf_symbol": "HDFCBANK.NS"},
    {"symbol": "ICICIBANK",  "name": "ICICI Bank Ltd",                      "sector": "Financials",  "yf_symbol": "ICICIBANK.NS"},
    {"symbol": "HINDUNILVR", "name": "Hindustan Unilever Ltd",              "sector": "FMCG",        "yf_symbol": "HINDUNILVR.NS"},
    {"symbol": "KOTAKBANK",  "name": "Kotak Mahindra Bank Ltd",             "sector": "Financials",  "yf_symbol": "KOTAKBANK.NS"},
    {"symbol": "BAJFINANCE", "name": "Bajaj Finance Ltd",                   "sector": "Financials",  "yf_symbol": "BAJFINANCE.NS"},
    {"symbol": "BHARTIARTL", "name": "Bharti Airtel Ltd",                   "sector": "Telecom",     "yf_symbol": "BHARTIARTL.NS"},
    {"symbol": "LT",         "name": "Larsen & Toubro Ltd",                 "sector": "Industrials", "yf_symbol": "LT.NS"},
    {"symbol": "WIPRO",      "name": "Wipro Ltd",                           "sector": "IT",          "yf_symbol": "WIPRO.NS"},
    {"symbol": "AXISBANK",   "name": "Axis Bank Ltd",                       "sector": "Financials",  "yf_symbol": "AXISBANK.NS"},
    {"symbol": "ASIANPAINT", "name": "Asian Paints Ltd",                    "sector": "Materials",   "yf_symbol": "ASIANPAINT.NS"},
    {"symbol": "MARUTI",     "name": "Maruti Suzuki India Ltd",             "sector": "Auto",        "yf_symbol": "MARUTI.NS"},
    {"symbol": "SUNPHARMA",  "name": "Sun Pharmaceutical Industries Ltd",   "sector": "Healthcare",  "yf_symbol": "SUNPHARMA.NS"},
    {"symbol": "TITAN",      "name": "Titan Company Ltd",                   "sector": "Consumer",    "yf_symbol": "TITAN.NS"},
    {"symbol": "ULTRACEMCO", "name": "UltraTech Cement Ltd",                "sector": "Materials",   "yf_symbol": "ULTRACEMCO.NS"},
    {"symbol": "HCLTECH",    "name": "HCL Technologies Ltd",                "sector": "IT",          "yf_symbol": "HCLTECH.NS"},
    {"symbol": "NESTLEIND",  "name": "Nestle India Ltd",                    "sector": "FMCG",        "yf_symbol": "NESTLEIND.NS"},
    {"symbol": "POWERGRID",  "name": "Power Grid Corporation of India Ltd", "sector": "Utilities",   "yf_symbol": "POWERGRID.NS"},
    {"symbol": "NTPC",       "name": "NTPC Ltd",                            "sector": "Utilities",   "yf_symbol": "NTPC.NS"},
    {"symbol": "COALINDIA",  "name": "Coal India Ltd",                      "sector": "Energy",      "yf_symbol": "COALINDIA.NS"},
    {"symbol": "DIVISLAB",   "name": "Divi's Laboratories Ltd",             "sector": "Healthcare",  "yf_symbol": "DIVISLAB.NS"},
    {"symbol": "GRASIM",     "name": "Grasim Industries Ltd",               "sector": "Materials",   "yf_symbol": "GRASIM.NS"},
    {"symbol": "CIPLA",      "name": "Cipla Ltd",                           "sector": "Healthcare",  "yf_symbol": "CIPLA.NS"},
    {"symbol": "BPCL",       "name": "Bharat Petroleum Corporation Ltd",    "sector": "Energy",      "yf_symbol": "BPCL.NS"},
    {"symbol": "ONGC",       "name": "Oil & Natural Gas Corporation Ltd",   "sector": "Energy",      "yf_symbol": "ONGC.NS"},
    {"symbol": "TECHM",      "name": "Tech Mahindra Ltd",                   "sector": "IT",          "yf_symbol": "TECHM.NS"},
    {"symbol": "TATASTEEL",  "name": "Tata Steel Ltd",                      "sector": "Materials",   "yf_symbol": "TATASTEEL.NS"},
    {"symbol": "TATAMOTORS", "name": "Tata Motors Ltd",                     "sector": "Auto",        "yf_symbol": "TATAMOTORS.NS"},
    {"symbol": "ADANIPORTS", "name": "Adani Ports and SEZ Ltd",             "sector": "Industrials", "yf_symbol": "ADANIPORTS.NS"},
    {"symbol": "JSWSTEEL",   "name": "JSW Steel Ltd",                       "sector": "Materials",   "yf_symbol": "JSWSTEEL.NS"},
    {"symbol": "HINDALCO",   "name": "Hindalco Industries Ltd",             "sector": "Materials",   "yf_symbol": "HINDALCO.NS"},
    {"symbol": "BAJAJFINSV", "name": "Bajaj Finserv Ltd",                   "sector": "Financials",  "yf_symbol": "BAJAJFINSV.NS"},
    {"symbol": "SBIN",       "name": "State Bank of India",                 "sector": "Financials",  "yf_symbol": "SBIN.NS"},
    {"symbol": "ITC",        "name": "ITC Ltd",                             "sector": "FMCG",        "yf_symbol": "ITC.NS"},
    {"symbol": "DRREDDY",    "name": "Dr. Reddy's Laboratories Ltd",        "sector": "Healthcare",  "yf_symbol": "DRREDDY.NS"},
    {"symbol": "EICHERMOT",  "name": "Eicher Motors Ltd",                   "sector": "Auto",        "yf_symbol": "EICHERMOT.NS"},
    {"symbol": "MPHASIS",    "name": "Mphasis Ltd",                         "sector": "IT",          "yf_symbol": "MPHASIS.NS"},
    {"symbol": "PERSISTENT", "name": "Persistent Systems Ltd",              "sector": "IT",          "yf_symbol": "PERSISTENT.NS"},
    {"symbol": "COFORGE",    "name": "Coforge Ltd",                         "sector": "IT",          "yf_symbol": "COFORGE.NS"},
    {"symbol": "TATAELXSI",  "name": "Tata Elxsi Ltd",                      "sector": "IT",          "yf_symbol": "TATAELXSI.NS"},
    {"symbol": "LTTS",       "name": "L&T Technology Services Ltd",         "sector": "IT",          "yf_symbol": "LTTS.NS"},
    {"symbol": "ZOMATO",     "name": "Zomato Ltd",                          "sector": "Consumer",    "yf_symbol": "ZOMATO.NS"},
    {"symbol": "NYKAA",      "name": "FSN E-Commerce Ventures Ltd",         "sector": "Consumer",    "yf_symbol": "NYKAA.NS"},
    {"symbol": "PAYTM",      "name": "One97 Communications Ltd",            "sector": "Financials",  "yf_symbol": "PAYTM.NS"},
    {"symbol": "POLICYBZR",  "name": "PB Fintech Ltd",                      "sector": "Financials",  "yf_symbol": "POLICYBZR.NS"},
    {"symbol": "LTIM",       "name": "LTIMindtree Ltd",                     "sector": "IT",          "yf_symbol": "LTIM.NS"},
    {"symbol": "ADANIENT",   "name": "Adani Enterprises Ltd",               "sector": "Industrials", "yf_symbol": "ADANIENT.NS"},
    {"symbol": "INDUSINDBK", "name": "IndusInd Bank Ltd",                   "sector": "Financials",  "yf_symbol": "INDUSINDBK.NS"},
]

_SAMPLE_DELISTED: list[dict] = [
    {"symbol": "HEXAWARE",    "name": "Hexaware Technologies Ltd",    "sector": "IT",          "yf_symbol": "HEXAWARE.NS",    "delisting_date": "2020-10-07", "delisting_reason": "voluntary delisting by promoter buyout"},
    {"symbol": "MINDTREE",    "name": "Mindtree Ltd",                 "sector": "IT",          "yf_symbol": "MINDTREE.NS",    "delisting_date": "2023-12-20", "delisting_reason": "merged into LTIMindtree (LTIM)"},
    {"symbol": "HDFC",        "name": "HDFC Ltd",                     "sector": "Financials",  "yf_symbol": "HDFC.NS",        "delisting_date": "2023-07-13", "delisting_reason": "merged into HDFC Bank (HDFCBANK)"},
    {"symbol": "RCOM",        "name": "Reliance Communications Ltd",  "sector": "Telecom",     "yf_symbol": "RCOM.NS",        "delisting_date": "2017-12-06", "delisting_reason": "suspended - insolvency proceedings"},
    {"symbol": "VIDEOCONIND", "name": "Videocon Industries Ltd",      "sector": "Consumer",    "yf_symbol": "VIDEOCONIND.NS", "delisting_date": "2020-06-08", "delisting_reason": "insolvency under IBC"},
    {"symbol": "JPASSOCIAT",  "name": "Jaiprakash Associates Ltd",    "sector": "Industrials", "yf_symbol": "JPASSOCIAT.NS",  "delisting_date": "2023-09-01", "delisting_reason": "suspended - debt resolution proceedings"},
    {"symbol": "SATYAMCOMP",  "name": "Satyam Computer Services Ltd", "sector": "IT",          "yf_symbol": None,             "delisting_date": "2009-05-07", "delisting_reason": "merged into Tech Mahindra (TECHM)"},
    {"symbol": "UNITECH",     "name": "Unitech Ltd",                  "sector": "Real Estate", "yf_symbol": "UNITECH.NS",     "delisting_date": "2019-08-01", "delisting_reason": "suspended - NCLT / regulatory action"},
]


def _parse_date(val: object) -> date | None:
    if val is None:
        return None
    try:
        if isinstance(val, float) and pd.isna(val):
            return None
    except TypeError:
        pass
    try:
        return date.fromisoformat(str(val))
    except ValueError:
        return None


def load_universe() -> int:
    active_csv = DATA_DIR / "equity_universe.csv"
    delisted_csv = DATA_DIR / "delisted_equities.csv"

    active_rows: list[dict] = []
    delisted_rows: list[dict] = []

    if active_csv.exists():
        active_rows = pd.read_csv(active_csv).to_dict("records")
        log.info("Loaded %d active equities from %s", len(active_rows), active_csv.name)
    else:
        log.warning("equity_universe.csv not found — using hardcoded sample (%d stocks)", len(_SAMPLE_ACTIVE))
        active_rows = _SAMPLE_ACTIVE

    if delisted_csv.exists():
        delisted_rows = pd.read_csv(delisted_csv).to_dict("records")
        log.info("Loaded %d delisted equities from %s", len(delisted_rows), delisted_csv.name)
    else:
        delisted_rows = _SAMPLE_DELISTED

    now = datetime.now(tz=timezone.utc)

    def _row(r: dict, is_active: bool) -> dict:
        return {
            "symbol":           r["symbol"],
            "name":             r.get("name") or "",
            "isin":             r.get("isin") or None,
            "sector":           r.get("sector") or None,
            "industry":         r.get("industry") or None,
            "listing_date":     _parse_date(r.get("listing_date")),
            "delisting_date":   _parse_date(r.get("delisting_date")),
            "delisting_reason": r.get("delisting_reason") or None,
            "is_active":        is_active,
            "yf_symbol":        r.get("yf_symbol") or (f"{r['symbol']}.NS" if is_active else None),
            "created_at":       now,
            "updated_at":       now,
        }

    rows = [_row(r, True) for r in active_rows] + [_row(r, False) for r in delisted_rows]

    with get_engine().begin() as conn:
        upsert_rows(
            conn, equities, rows,
            conflict_cols=["symbol"],
            update_cols=["name", "sector", "industry", "yf_symbol", "is_active",
                         "delisting_date", "delisting_reason", "updated_at"],
        )

    log.info("Upserted %d equities (active=%d  delisted=%d)", len(rows), len(active_rows), len(delisted_rows))
    return len(rows)
