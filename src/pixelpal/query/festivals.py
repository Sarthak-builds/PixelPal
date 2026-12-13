"""Festival date ranges from the sourced table (ADR 0020).

The table `data/festivals.json` was collected from published calendars and is not verified by the
owner. A festival phrase gives the festival day plus or minus two days. With no year in the text,
the most recent festival day on or before today wins (the past is preferred, like the S5 table).
"""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from pixelpal.query.types import TimeRange

DATA_FILE = Path(__file__).parent / "data" / "festivals.json"
WINDOW_DAYS = 2  # start value from ADR 0014
_NAMES = {
    "diwali": "diwali",
    "deepavali": "diwali",
    "holi": "holi",
    "eid al-fitr": "eid_al_fitr",
    "eid al fitr": "eid_al_fitr",
    "eid ul fitr": "eid_al_fitr",
    "eid": "eid_al_fitr",
    "dussehra": "dussehra",
    "dasara": "dussehra",
    "vijayadashami": "dussehra",
    "raksha bandhan": "raksha_bandhan",
    "rakhi": "raksha_bandhan",
    "ganesh chaturthi": "ganesh_chaturthi",
}
_PATTERN = re.compile(
    r"\b(" + "|".join(sorted((re.escape(n) for n in _NAMES), key=len, reverse=True)) + r")\b"
)
_YEAR = re.compile(r"\b(20\d{2})\b")


@dataclass(frozen=True)
class FestivalRow:
    name: str
    year: int
    date: str  # YYYY-MM-DD


def load_festivals(path: Path = DATA_FILE) -> tuple[FestivalRow, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return tuple(FestivalRow(r["name"], int(r["year"]), r["date"]) for r in raw["festivals"])


def _window(now: datetime, day: date) -> TimeRange:
    start = datetime(day.year, day.month, day.day, tzinfo=now.tzinfo) - timedelta(days=WINDOW_DAYS)
    return TimeRange(start, start + timedelta(days=2 * WINDOW_DAYS + 1))


def festival_range(
    text: str, now: datetime, table: tuple[FestivalRow, ...] | None = None
) -> TimeRange | None:
    """The range of the first festival named in `text`, or None (unknown festival or year)."""
    found = _PATTERN.search(text.lower())
    if found is None:
        return None
    name = _NAMES[found.group(1)]
    rows = {
        r.year: date.fromisoformat(r.date) for r in (table or load_festivals()) if r.name == name
    }
    year = _YEAR.search(text)
    if year is not None:
        day = rows.get(int(year.group(1)))
    else:
        past = [d for d in rows.values() if d <= now.date()]
        day = max(past) if past else None
    return None if day is None else _window(now, day)
