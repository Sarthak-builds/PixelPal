from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pixelpal.perception.exif_time import resolve_time

MTIME = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def test_exif_offset_used_when_present() -> None:
    exif = {"DateTimeOriginal": "2026:11:14 18:30:05", "OffsetTimeOriginal": "+05:30"}

    resolved = resolve_time(filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="Asia/Kolkata")

    # 18:30:05 local minus 5 h 30 min is 13:00:05 UTC (worked by hand).
    assert resolved.taken_at_utc == datetime(2026, 11, 14, 13, 0, 5, tzinfo=UTC)
    assert resolved.time_source == "exif_offset"
    assert resolved.confidence == 1.0


def test_home_timezone_used_when_offset_missing() -> None:
    exif = {"DateTimeOriginal": "2026:11:14 18:30:05"}

    resolved = resolve_time(
        filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="America/New_York"
    )

    # 14 November is winter time in New York (UTC-5): 18:30:05 local is 23:30:05 UTC.
    assert resolved.taken_at_utc == datetime(2026, 11, 14, 23, 30, 5, tzinfo=UTC)
    assert resolved.time_source == "exif_home_tz"
    assert resolved.confidence == 0.8


def test_gps_offset_used_when_exif_has_no_offset() -> None:
    exif = {
        "DateTimeOriginal": "2026:11:14 18:30:05",
        "GPSDateStamp": "2026:11:14",
        "GPSTimeStamp": "13:00:04",
    }

    resolved = resolve_time(
        filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="America/New_York"
    )

    # Local 18:30:05 minus GPS UTC 13:00:04 is 5 h 30 min 1 s: rounded to +05:30.
    # The home timezone (New York) must NOT be used here.
    assert resolved.taken_at_utc == datetime(2026, 11, 14, 13, 0, 5, tzinfo=UTC)
    assert resolved.time_source == "exif_gps"
    assert resolved.confidence == 0.9


def test_filename_date_used_when_no_exif() -> None:
    resolved = resolve_time(
        filename="IMG_20261114_183005.jpg", exif={}, mtime_utc=MTIME, home_tz="Asia/Kolkata"
    )

    # The name holds the phone's wall clock: 18:30:05 in Kolkata (UTC+5:30) is 13:00:05 UTC.
    assert resolved.taken_at_utc == datetime(2026, 11, 14, 13, 0, 5, tzinfo=UTC)
    assert resolved.time_source == "filename"
    assert resolved.confidence == 0.6


def test_filename_confidence_is_at_most_0_4_when_name_is_whatsapp() -> None:
    resolved = resolve_time(
        filename="IMG-20261114-WA0007.jpg", exif={}, mtime_utc=MTIME, home_tz="Asia/Kolkata"
    )

    # No time of day in the name: noon in Kolkata (UTC+5:30) is 06:30 UTC.
    assert resolved.taken_at_utc == datetime(2026, 11, 14, 6, 30, 0, tzinfo=UTC)
    assert resolved.time_source == "filename"
    assert resolved.confidence <= 0.4


def test_mtime_used_when_nothing_else() -> None:
    mtime = datetime(2026, 5, 6, 7, 8, 9, tzinfo=UTC)

    resolved = resolve_time(filename="photo.jpg", exif={}, mtime_utc=mtime, home_tz="Asia/Kolkata")

    assert resolved.taken_at_utc == mtime
    assert resolved.time_source == "mtime"
    assert resolved.confidence == 0.2


def test_filename_used_when_exif_date_is_zero_placeholder() -> None:
    exif = {"DateTimeOriginal": "0000:00:00 00:00:00"}  # cameras write this when no clock is set

    resolved = resolve_time(
        filename="IMG_20261114_183005.jpg", exif=exif, mtime_utc=MTIME, home_tz="Asia/Kolkata"
    )

    assert resolved.time_source == "filename"
    assert resolved.taken_at_utc == datetime(2026, 11, 14, 13, 0, 5, tzinfo=UTC)


def test_home_timezone_used_when_offset_is_malformed() -> None:
    exif = {"DateTimeOriginal": "2026:11:14 18:30:05", "OffsetTimeOriginal": "garbage"}

    resolved = resolve_time(filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="Asia/Kolkata")

    assert resolved.time_source == "exif_home_tz"
    assert resolved.taken_at_utc == datetime(2026, 11, 14, 13, 0, 5, tzinfo=UTC)


def test_mtime_used_when_filename_date_is_impossible() -> None:
    mtime = datetime(2026, 5, 6, 7, 8, 9, tzinfo=UTC)

    resolved = resolve_time(
        filename="IMG_20261340_183005.jpg", exif={}, mtime_utc=mtime, home_tz="Asia/Kolkata"
    )  # month 13 and day 40 do not exist

    assert resolved.time_source == "mtime"
    assert resolved.taken_at_utc == mtime


def _offset_text(offset: timedelta) -> str:
    minutes = int(abs(offset).total_seconds() // 60)
    return f"{'-' if offset < timedelta(0) else '+'}{minutes // 60:02d}:{minutes % 60:02d}"


@given(
    moment=st.datetimes(min_value=datetime(1990, 1, 1), max_value=datetime(2100, 1, 1)),
    quarter_hours=st.integers(min_value=-56, max_value=56),  # -14 h to +14 h in 15-minute steps
)
def test_exif_round_trip_is_exact_when_written_with_an_offset(
    moment: datetime, quarter_hours: int
) -> None:
    offset = timedelta(minutes=15 * quarter_hours)
    aware = moment.replace(microsecond=0, tzinfo=timezone(offset))
    exif = {
        "DateTimeOriginal": aware.strftime("%Y:%m:%d %H:%M:%S"),
        "OffsetTimeOriginal": _offset_text(offset),
    }

    resolved = resolve_time(filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="Asia/Kolkata")

    assert resolved.taken_at_utc == aware.astimezone(UTC)  # exact to the second


def test_home_timezone_used_when_offset_minutes_are_not_valid() -> None:
    exif = {"DateTimeOriginal": "2026:11:14 18:30:05", "OffsetTimeOriginal": "+05:75"}

    resolved = resolve_time(filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="Asia/Kolkata")

    assert resolved.time_source == "exif_home_tz"  # minutes must be 00 to 59


def test_resolve_raises_when_mtime_is_not_timezone_aware() -> None:
    naive = datetime(2026, 5, 6, 7, 8, 9)  # no zone: it would be read in the machine's zone

    with pytest.raises(ValueError, match="timezone-aware"):
        resolve_time(filename="x.jpg", exif={}, mtime_utc=naive, home_tz="Asia/Kolkata")


def test_resolve_raises_when_home_timezone_is_unknown() -> None:
    exif = {"DateTimeOriginal": "2026:11:14 18:30:05", "OffsetTimeOriginal": "+05:30"}

    # A wrong setting must fail the same way for every photo, even when this photo has an offset.
    with pytest.raises(ValueError, match="home timezone"):
        resolve_time(filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="Nope/Zone")


def test_mtime_used_when_exif_year_is_not_plausible() -> None:
    exif = {"DateTimeOriginal": "0001:01:01 00:00:00", "OffsetTimeOriginal": "+05:30"}

    resolved = resolve_time(filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="Asia/Kolkata")

    assert resolved.time_source == "mtime"  # a clock stuck at year 1 is bad data, not a crash


def test_exif_offset_used_when_text_has_spaces_around() -> None:
    exif = {"DateTimeOriginal": " 2026:11:14 18:30:05 ", "OffsetTimeOriginal": " +05:30 "}

    resolved = resolve_time(filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="Asia/Kolkata")

    assert resolved.time_source == "exif_offset"
    assert resolved.taken_at_utc == datetime(2026, 11, 14, 13, 0, 5, tzinfo=UTC)


def test_filename_date_used_when_name_is_lower_case() -> None:
    resolved = resolve_time(
        filename="img_20261114_183005.jpg", exif={}, mtime_utc=MTIME, home_tz="Asia/Kolkata"
    )

    assert resolved.time_source == "filename"


def test_first_occurrence_used_when_local_time_happens_twice() -> None:
    # 1 November 2026, 01:30 happens twice in New York (clocks go back). We pick the first one.
    exif = {"DateTimeOriginal": "2026:11:01 01:30:00"}

    resolved = resolve_time(
        filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="America/New_York"
    )

    assert resolved.taken_at_utc == datetime(2026, 11, 1, 5, 30, 0, tzinfo=UTC)  # still UTC-4


def test_standard_time_used_when_local_time_does_not_exist() -> None:
    # 8 March 2026, 02:30 never happens in New York (clocks go forward). We read it as UTC-5.
    exif = {"DateTimeOriginal": "2026:03:08 02:30:00"}

    resolved = resolve_time(
        filename="x.jpg", exif=exif, mtime_utc=MTIME, home_tz="America/New_York"
    )

    assert resolved.taken_at_utc == datetime(2026, 3, 8, 7, 30, 0, tzinfo=UTC)
