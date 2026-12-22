"""TemporalResolver (ticket 7.2): own regex/gazetteer first, dateparser as fallback (ADR 0014).

Only the first time phrase in the text counts. Ranges such as "from March to May" are not built.
Festival dates are ticket 7.3 and have no hook here yet.
"""

import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from dateparser.search import search_dates  # type: ignore[import-untyped]

from pixelpal.query.festivals import festival_range
from pixelpal.query.types import TimeRange

_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
_MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
_MONTH_ABBR = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_ALL_MONTHS = _MONTHS | _MONTH_ABBR
_WEEKDAY_RE = "|".join(sorted(_WEEKDAYS, key=len, reverse=True))
_ALL_MONTHS_RE = "|".join(sorted(_ALL_MONTHS, key=len, reverse=True))
_FULL_MONTHS_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))
_TOD_WINDOWS = {"morning": (5, 12), "afternoon": (12, 17), "evening": (17, 20)}


def _start_of_day(now: datetime, day: date, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=now.tzinfo)


def _day_range(now: datetime, day: date) -> TimeRange:
    return TimeRange(_start_of_day(now, day), _start_of_day(now, day + timedelta(days=1)))


def _night_range(now: datetime, start_day: date) -> TimeRange:
    return TimeRange(
        _start_of_day(now, start_day, 20),
        _start_of_day(now, start_day + timedelta(days=1), 5),
    )


def _time_of_day_range(now: datetime, qualifier: str, name: str) -> TimeRange:
    day = now.date()
    if qualifier == "last":
        day -= timedelta(days=1)
    if name == "night":
        return _night_range(now, day)
    start_hour, end_hour = _TOD_WINDOWS[name]
    return TimeRange(_start_of_day(now, day, start_hour), _start_of_day(now, day, end_hour))


def _weekday_range(now: datetime, qualifier: str, weekday: int) -> TimeRange:
    today = now.date()
    if qualifier == "this":
        day = today - timedelta(days=today.weekday()) + timedelta(days=weekday)
    else:
        day = today - timedelta(days=(today.weekday() - weekday) % 7)
    return _day_range(now, day)


def _weekend_range(now: datetime, qualifier: str) -> TimeRange:
    saturday = now.date() - timedelta(days=now.date().weekday()) + timedelta(days=5)
    if qualifier == "last":
        saturday -= timedelta(days=7)
    return TimeRange(
        _start_of_day(now, saturday),
        _start_of_day(now, saturday + timedelta(days=2)),
    )


def _week_range(now: datetime, qualifier: str) -> TimeRange:
    monday = now.date() - timedelta(days=now.date().weekday())
    if qualifier == "last":
        monday -= timedelta(days=7)
    elif qualifier == "next":
        monday += timedelta(days=7)
    return TimeRange(_start_of_day(now, monday), _start_of_day(now, monday + timedelta(days=7)))


def _month_range(now: datetime, month: int, year: int | None = None) -> TimeRange:
    if year is None:
        year = now.year
        if month > now.month:
            year -= 1
    next_year = year + 1 if month == 12 else year
    next_month = 1 if month == 12 else month + 1
    return TimeRange(
        datetime(year, month, 1, tzinfo=now.tzinfo),
        datetime(next_year, next_month, 1, tzinfo=now.tzinfo),
    )


def _year_range(now: datetime, year: int) -> TimeRange:
    return TimeRange(
        datetime(year, 1, 1, tzinfo=now.tzinfo),
        datetime(year + 1, 1, 1, tzinfo=now.tzinfo),
    )


def _explicit_date_range(
    now: datetime, day: int, month: int, year: int | None = None
) -> TimeRange | None:
    if year is None:
        year = now.year
        try:
            if date(year, month, day) > now.date():
                year -= 1
        except ValueError:
            return None
    try:
        return _day_range(now, date(year, month, day))
    except ValueError:
        return None


def _christmas_range(now: datetime) -> TimeRange:
    year = now.year
    if date(year, 12, 25) > now.date():
        year -= 1
    return _day_range(now, date(year, 12, 25))


def _m_yesterday(_match: re.Match[str], now: datetime) -> TimeRange:
    return _day_range(now, now.date() - timedelta(days=1))


def _m_today(_match: re.Match[str], now: datetime) -> TimeRange:
    return _day_range(now, now.date())


def _m_tomorrow(_match: re.Match[str], now: datetime) -> TimeRange:
    return _day_range(now, now.date() + timedelta(days=1))


def _m_days_ago(match: re.Match[str], now: datetime) -> TimeRange:
    return _day_range(now, now.date() - timedelta(days=int(match.group(1))))


def _m_days_from_now(match: re.Match[str], now: datetime) -> TimeRange:
    return _day_range(now, now.date() + timedelta(days=int(match.group(1))))


def _m_time_of_day(match: re.Match[str], now: datetime) -> TimeRange:
    return _time_of_day_range(now, match.group(1), match.group(2))


def _m_tonight(_match: re.Match[str], now: datetime) -> TimeRange:
    return _night_range(now, now.date())


def _m_weekday(match: re.Match[str], now: datetime) -> TimeRange:
    qualifier = match.group(1) or ""
    return _weekday_range(now, qualifier, _WEEKDAYS[match.group(2)])


def _m_weekend(match: re.Match[str], now: datetime) -> TimeRange:
    return _weekend_range(now, match.group(1))


def _m_week(match: re.Match[str], now: datetime) -> TimeRange:
    return _week_range(now, match.group(1))


def _m_month_offset(match: re.Match[str], now: datetime) -> TimeRange:
    previous = now.month - 1 or 12
    year = now.year if now.month > 1 else now.year - 1
    return _month_range(now, previous, year)


def _m_this_month(_match: re.Match[str], now: datetime) -> TimeRange:
    return _month_range(now, now.month, now.year)


def _m_year(match: re.Match[str], now: datetime) -> TimeRange:
    offset = -1 if match.group(1) == "last" else 0
    return _year_range(now, now.year + offset)


def _m_bare_year(match: re.Match[str], now: datetime) -> TimeRange:
    return _year_range(now, int(match.group(1)))


def _m_christmas(_match: re.Match[str], now: datetime) -> TimeRange:
    return _christmas_range(now)


def _m_slash_full(match: re.Match[str], now: datetime) -> TimeRange | None:
    return _explicit_date_range(now, int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _m_slash_short(match: re.Match[str], now: datetime) -> TimeRange | None:
    return _explicit_date_range(now, int(match.group(1)), int(match.group(2)))


def _m_day_month(match: re.Match[str], now: datetime) -> TimeRange | None:
    year = int(match.group(3)) if match.group(3) else None
    return _explicit_date_range(now, int(match.group(1)), _ALL_MONTHS[match.group(2)], year)


def _m_month(match: re.Match[str], now: datetime) -> TimeRange:
    year = int(match.group(2)) if match.group(2) else None
    return _month_range(now, _MONTHS[match.group(1)], year)


_Matcher = tuple[re.Pattern[str], Callable[[re.Match[str], datetime], TimeRange | None]]

_MATCHERS: tuple[_Matcher, ...] = (
    (re.compile(r"\b(last|this|next)\s+weekend\b"), _m_weekend),
    (re.compile(r"\b(last|this|next)\s+week\b"), _m_week),
    (re.compile(r"\b(last|this)\s+month\b"), _m_month_offset),
    (re.compile(r"\b(last|this)\s+year\b"), _m_year),
    (re.compile(r"\b(this|last)\s+(morning|afternoon|evening|night)\b"), _m_time_of_day),
    (re.compile(r"\b(?:in|during|of)\s+((?:19|20)\d{2})\b"), _m_bare_year),
    (re.compile(r"\btonight\b"), _m_tonight),
    (re.compile(r"\byesterday\b"), _m_yesterday),
    (re.compile(r"\btoday\b"), _m_today),
    (re.compile(r"\btomorrow\b"), _m_tomorrow),
    (re.compile(r"\b(\d+)\s+days?\s+ago\b"), _m_days_ago),
    (re.compile(r"\b(\d+)\s+days?\s+from\s+now\b"), _m_days_from_now),
    (re.compile(rf"\b(?:(on|last|this)\s+)?({_WEEKDAY_RE})\b"), _m_weekday),
    (re.compile(r"\bchristmas\b"), _m_christmas),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), _m_slash_full),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})\b"), _m_slash_short),
    (
        re.compile(rf"\b(\d{{1,2}})\s+({_ALL_MONTHS_RE})\b(?:\s+(\d{{4}}))?"),
        _m_day_month,
    ),
    (re.compile(rf"\b({_FULL_MONTHS_RE})\b(?:\s+(\d{{4}}))?"), _m_month),
)


def _first_own_match(text: str, now: datetime) -> TimeRange | None:
    best: tuple[int, int, TimeRange] | None = None
    for pattern, build in _MATCHERS:
        for match in pattern.finditer(text):
            resolved = build(match, now)
            if resolved is None:
                continue
            key = (match.start(), -(match.end() - match.start()))
            if best is None or key < (best[0], best[1]):
                best = (match.start(), -(match.end() - match.start()), resolved)
    return None if best is None else best[2]


def _dateparser_fallback(text: str, now: datetime) -> TimeRange | None:
    settings: dict[str, object] = {
        "RELATIVE_BASE": now.replace(tzinfo=None),
        "PREFER_DATES_FROM": "past",
        "DATE_ORDER": "DMY",
        "RETURN_TIME_SPAN": True,
        "TIMEZONE": str(now.tzinfo),
        "RETURN_AS_TIMEZONE_AWARE": True,
    }
    found = search_dates(text, languages=["en", "hi"], settings=settings)
    if not found:
        return None
    value = found[0][1]
    if isinstance(value, tuple):
        value = value[0]
    if not isinstance(value, datetime):
        return None
    start = value.astimezone(now.tzinfo).replace(hour=0, minute=0, second=0, microsecond=0)
    return TimeRange(start, start + timedelta(days=1))


def resolve(text: str, now: datetime, home_tz: ZoneInfo) -> TimeRange | None:
    """Resolve the first time phrase in `text`. Return `None` when the phrase cannot be resolved."""
    local_now = now.astimezone(home_tz)
    lowered = text.lower()
    festival = festival_range(lowered, local_now)
    if festival is not None:
        return festival
    own = _first_own_match(lowered, local_now)
    if own is not None:
        return own
    return _dateparser_fallback(lowered, local_now)
