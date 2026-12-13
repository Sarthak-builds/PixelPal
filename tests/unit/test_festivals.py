from datetime import datetime
from zoneinfo import ZoneInfo

from pixelpal.query.festivals import FestivalRow, festival_range, load_festivals
from pixelpal.query.temporal import resolve
from pixelpal.query.types import TimeRange

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=IST)
TABLE = (
    FestivalRow("diwali", 2025, "2025-10-20"),
    FestivalRow("diwali", 2026, "2026-11-08"),
    FestivalRow("holi", 2026, "2026-03-04"),
    FestivalRow("holi", 2027, "2027-03-22"),
)


def at(y: int, m: int, d: int) -> datetime:
    return datetime(y, m, d, tzinfo=IST)


def test_festival_range_is_day_plus_minus_two_when_year_given() -> None:
    result = festival_range("photos from diwali 2025", NOW, TABLE)

    assert result == TimeRange(at(2025, 10, 18), at(2025, 10, 23))


def test_festival_year_is_most_recent_past_when_no_year_given() -> None:
    result = festival_range("holi photos", NOW, TABLE)  # 2027 is in the future

    assert result == TimeRange(at(2026, 3, 2), at(2026, 3, 7))


def test_festival_alias_deepavali_matches_diwali() -> None:
    assert festival_range("deepavali", NOW, TABLE) == festival_range("diwali", NOW, TABLE)


def test_unknown_year_gives_none() -> None:
    assert festival_range("diwali 2040", NOW, TABLE) is None


def test_text_without_festival_gives_none() -> None:
    assert festival_range("who was with me last week", NOW, TABLE) is None


def test_resolver_uses_festival_before_other_rules() -> None:
    result = resolve("diwali 2025", NOW, IST)

    assert result is not None and result.start.date().isoformat() == "2025-10-18"


def test_real_table_has_rows_for_all_six_festivals() -> None:
    names = {row.name for row in load_festivals()}

    assert names == {
        "diwali",
        "holi",
        "eid_al_fitr",
        "dussehra",
        "raksha_bandhan",
        "ganesh_chaturthi",
    }


def test_holiday_is_not_a_festival_name() -> None:
    assert festival_range("photos from my holiday", NOW, TABLE) is None
