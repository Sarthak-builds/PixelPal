"""Golden table for S5. Each row is a PRODUCT DECISION about what a phrase means.

Fixed base ("now"): Sunday 2026-12-13 12:00 in Asia/Kolkata. Ranges are half-open [start, end).
Conventions chosen (owner: please review):
- Weeks run Monday to Sunday. Weekend = Saturday and Sunday.
- Past is preferred: "on Monday" = the most recent Monday before or on today.
- Night = 20:00 to 05:00 (same as the home rule in architecture.md 7.3). Morning = 05:00 to 12:00.
- Dates are day-first (DMY): "1/2" = 1 February.
- A phrase that is too vague to resolve (Hinglish "kal" = yesterday or tomorrow) must give None.
- Festivals with moving dates (Diwali, Holi) are the job of our own festival table, so they are not rows.
  "Christmas" has a fixed date, so it is a row. "Past" wins: Christmas = 25 Dec 2025.

Expected status: 12 of the 24 rows FAIL with dateparser alone (see s5_results.md). They are the
target for our own resolver in phase 07 and stay red until then. Nothing here is skipped.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from s5_dates import resolve

IST = ZoneInfo("Asia/Kolkata")
BASE = datetime(2026, 12, 13, 12, 0, tzinfo=IST)


def at(y: int, m: int, d: int, hour: int = 0) -> datetime:
    return datetime(y, m, d, hour, tzinfo=IST)


# (phrase, expected [start, end) or None)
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


@pytest.mark.parametrize(("phrase", "expected"), GOLDEN, ids=[g[0] for g in GOLDEN])
def test_phrase_resolves_to_expected_range_when_base_is_fixed(
    phrase: str, expected: tuple[datetime, datetime] | None
) -> None:
    assert resolve(phrase, BASE) == expected
