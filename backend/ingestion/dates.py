"""Date range handed to yfinance by the ingestion fetchers."""

from datetime import date, datetime, time, timedelta, timezone

import config

IST = timezone(timedelta(hours=5, minutes=30))
# NSE closes at 15:30 IST; allow time for the daily bar to settle.
BAR_FINAL_AT = time(16, 0)


def yf_end_date(now: datetime | None = None) -> str:
    """
    Return the `end` argument for yfinance, which is exclusive.

    The last day fetched is DATA_END_DATE (inclusive) or today, but never a day
    whose bar may still be partial.
    """
    now = (now or datetime.now(IST)).astimezone(IST)
    last = now.date() if now.time() >= BAR_FINAL_AT else now.date() - timedelta(days=1)
    if config.DATA_END_DATE:
        last = min(last, date.fromisoformat(config.DATA_END_DATE))
    return (last + timedelta(days=1)).isoformat()
