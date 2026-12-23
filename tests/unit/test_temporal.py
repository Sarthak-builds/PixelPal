"""TemporalResolver contract (ticket 7.2). The golden table is the S5 product rule.

Base time is Sunday 2026-12-13 12:00 in Asia/Kolkata. Ranges are half-open [start, end).
Weeks run Monday to Sunday. Weekend = Saturday and Sunday. The past is preferred.
Night = 20:00 to 05:00. Morning = 05:00 to 12:00. Dates are day-first. "Christmas" = 25 Dec 2025.
"""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from pixelpal.query.temporal import resolve
from pixelpal.query.types import TimeRange

IST = ZoneInfo("Asia/Kolkata")
BASE = datetime(2026, 12, 13, 12, 0, tzinfo=IST)


def at(year: int, month: int, day: int, hour: int = 0) -> datetime:
    return datetime(year, month, day, hour, tzinfo=IST)


GOLDEN: list[tuple[str, tuple[datetime, datetime] | None]] = [
    # relative days
    ("yesterday", (at(2026, 12, 12), at(2026, 12, 13))),
    ("2 days ago", (at(2026, 12, 11), at(2026, 12, 12))),
    ("last night", (at(2026, 12, 12, 20), at(2026, 12, 13, 5))),
    ("this morning", (at(2026, 12, 13, 5), at(2026, 12, 13, 12))),
    # weekdays (today is Sunday)
    ("on Monday", (at(2026, 12, 7), at(2026, 12, 8))),
    ("last Friday", (at(2026, 12, 11), at(2026, 12, 12))),
    ("last Monday", (at(2026, 12, 7), at(2026, 12, 8))),
    ("this Sunday", (at(2026, 12, 13), at(2026, 12, 14))),
    # weeks and weekends
    ("last weekend", (at(2026, 12, 5), at(2026, 12, 7))),
    ("this weekend", (at(2026, 12, 12), at(2026, 12, 14))),
    ("last week", (at(2026, 11, 30), at(2026, 12, 7))),
    ("this week", (at(2026, 12, 7), at(2026, 12, 14))),
    # months and years
    ("in November", (at(2026, 11, 1), at(2026, 12, 1))),
    ("March", (at(2026, 3, 1), at(2026, 4, 1))),
    ("last month", (at(2026, 11, 1), at(2026, 12, 1))),
    ("last year", (at(2025, 1, 1), at(2026, 1, 1))),
    ("November 2025", (at(2025, 11, 1), at(2025, 12, 1))),
    ("in 2025", (at(2025, 1, 1), at(2026, 1, 1))),
    # explicit dates, day-first
    ("15 Aug", (at(2026, 8, 15), at(2026, 8, 16))),
    ("15/08/2025", (at(2025, 8, 15), at(2025, 8, 16))),
    ("1/2", (at(2026, 2, 1), at(2026, 2, 2))),
    ("Christmas", (at(2025, 12, 25), at(2025, 12, 26))),
    # must not guess
    ("kal", None),
    ("who was with me at the cafe", None),
    ("how many photos do I have", None),
]


@pytest.mark.parametrize(
    ("phrase", "expected"),
    GOLDEN,
    ids=[row[0] for row in GOLDEN],
)
def test_phrase_resolves_to_expected_range_when_base_is_fixed(
    phrase: str, expected: tuple[datetime, datetime] | None
) -> None:
    want = None if expected is None else TimeRange(expected[0], expected[1])

    assert resolve(phrase, BASE, IST) == want


def test_unresolvable_phrase_gives_none() -> None:
    assert resolve("kal", BASE, IST) is None


def test_first_phrase_only_used_when_two_present() -> None:
    assert resolve("photos from yesterday and last week", BASE, IST) == TimeRange(
        at(2026, 12, 12), at(2026, 12, 13)
    )


def test_home_tz_applied() -> None:
    now = datetime(2026, 12, 13, 20, 0, tzinfo=UTC)

    assert resolve("yesterday", now, IST) == TimeRange(
        datetime(2026, 12, 13, tzinfo=IST), datetime(2026, 12, 14, tzinfo=IST)
    )
    assert resolve("yesterday", now, UTC) == TimeRange(
        datetime(2026, 12, 12, tzinfo=UTC), datetime(2026, 12, 13, tzinfo=UTC)
    )


def test_phrase_inside_a_longer_sentence_resolves() -> None:
    assert resolve("who was with me at the cafe last friday", BASE, IST) == TimeRange(
        at(2026, 12, 11), at(2026, 12, 12)
    )
