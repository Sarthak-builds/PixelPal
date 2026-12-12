"""Spike S5: how far does dateparser alone get? Throwaway; never imported by src/.

Baseline only: find the first date in the text and turn it into a whole-day range.
Words for weeks, months, years, weekends and parts of a day are NOT handled here, so the
golden table shows how much our own rules (ADR 0014) must add.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dateparser.search import search_dates

HOME_TZ = "Asia/Kolkata"
LANGUAGES = ["en", "hi"]


def resolve(text: str, base: datetime) -> tuple[datetime, datetime] | None:
    settings = {
        "RELATIVE_BASE": base.replace(tzinfo=None),
        "PREFER_DATES_FROM": "past",
        "DATE_ORDER": "DMY",
        "RETURN_TIME_SPAN": True,
        "TIMEZONE": HOME_TZ,
        "RETURN_AS_TIMEZONE_AWARE": True,
    }
    # Auto language detection matched "me", "do" and "PAN" as dates; limit the languages.
    found = search_dates(text, languages=LANGUAGES, settings=settings)
    if not found:
        return None
    first = found[0][1]
    if isinstance(first, tuple):  # RETURN_TIME_SPAN can return (start, end)
        first = first[0]
    start = first.astimezone(ZoneInfo(HOME_TZ)).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=1)
