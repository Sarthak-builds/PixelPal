"""When was this photo taken? Five sources, tried in order (ADR 0008).

A pure function: it reads no file, no clock and no database. The caller passes the EXIF tag text
(`GPSTimeStamp` as `HH:MM:SS` text), the file name, the file's modified time (timezone-aware), and
the home timezone name. Timezone names come from the `tzdata` package (read-only reference data).
A tag we cannot read counts as missing, and the next source is tried. A wrong setting (an unknown
home timezone, a naive modified time) is a bug in the caller, so it raises at once.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TimeSource = Literal["exif_offset", "exif_gps", "exif_home_tz", "filename", "mtime"]

_EXIF_FORMAT = "%Y:%m:%d %H:%M:%S"
_NAME_FORMAT = "%Y%m%d%H%M%S"
_QUARTER_HOUR_SECONDS = 15 * 60
_MAX_OFFSET = timedelta(hours=14)  # the largest real UTC offset is +14:00
# A camera clock stuck at year 1 is bad data. This range also keeps `astimezone` from overflowing.
_PLAUSIBLE_YEARS = range(1970, 2101)


@dataclass(frozen=True)
class ResolvedTime:
    taken_at_utc: datetime  # timezone-aware, UTC
    time_source: TimeSource
    confidence: float  # 0.0 to 1.0


def resolve_time(
    *, filename: str, exif: Mapping[str, str], mtime_utc: datetime, home_tz: str
) -> ResolvedTime:
    if mtime_utc.tzinfo is None:
        raise ValueError("mtime_utc must be timezone-aware")
    home = _home_zone(home_tz)  # checked first, so a wrong setting fails for every photo
    local = _parse_time(exif.get("DateTimeOriginal"), _EXIF_FORMAT)
    if local is not None:
        offset = _parse_offset(exif.get("OffsetTimeOriginal"))
        if offset is not None:
            return _resolved(local, offset, "exif_offset", 1.0)
        gps_offset = _offset_from_gps(local, exif)
        if gps_offset is not None:
            return _resolved(local, gps_offset, "exif_gps", 0.9)
        return _resolved(local, home, "exif_home_tz", 0.8)
    from_name = _from_filename(filename, home)
    if from_name is not None:
        return from_name
    return ResolvedTime(mtime_utc.astimezone(UTC), "mtime", 0.2)


def _home_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError(f"unknown home timezone: {name!r}") from error


def _resolved(local: datetime, zone: tzinfo, source: TimeSource, confidence: float) -> ResolvedTime:
    return ResolvedTime(local.replace(tzinfo=zone).astimezone(UTC), source, confidence)


def _offset_from_gps(local: datetime, exif: Mapping[str, str]) -> timezone | None:
    """Local wall clock minus the GPS UTC time, rounded to 15 minutes (zones are whole quarters)."""
    date, clock = exif.get("GPSDateStamp"), exif.get("GPSTimeStamp")
    if date is None or clock is None:
        return None
    gps_utc = _parse_time(f"{date} {clock}", _EXIF_FORMAT)
    if gps_utc is None:
        return None
    quarters = round((local - gps_utc).total_seconds() / _QUARTER_HOUR_SECONDS)
    offset = timedelta(minutes=15 * quarters)
    return timezone(offset) if abs(offset) <= _MAX_OFFSET else None


# Phone file names that carry the capture time (architecture.md section 6).
_NAME_WITH_TIME = re.compile(r"(?:IMG_|Screenshot_)(\d{8})[_-](\d{6})", re.IGNORECASE | re.ASCII)
_NAME_WHATSAPP = re.compile(r"IMG-(\d{8})-WA\d+", re.IGNORECASE | re.ASCII)


def _from_filename(filename: str, home: ZoneInfo) -> ResolvedTime | None:
    match = _NAME_WITH_TIME.search(filename)
    if match is not None:
        local = _parse_time(f"{match[1]}{match[2]}", _NAME_FORMAT)
        if local is not None:
            return _resolved(local, home, "filename", 0.6)
    whatsapp = _NAME_WHATSAPP.search(filename)
    if whatsapp is not None:
        # The date is when the file arrived and there is no time: take noon, confidence <= 0.4.
        local = _parse_time(f"{whatsapp[1]}120000", _NAME_FORMAT)
        if local is not None:
            return _resolved(local, home, "filename", 0.4)
    return None


def _parse_time(text: str | None, time_format: str) -> datetime | None:
    """A tag we cannot read counts as missing (placeholders, impossible dates)."""
    if text is None:
        return None
    try:
        moment = datetime.strptime(text.strip(), time_format)
    except ValueError:
        return None
    return moment if moment.year in _PLAUSIBLE_YEARS else None


_OFFSET = re.compile(r"([+-])(\d{2}):([0-5]\d)", re.ASCII)  # minutes are 00 to 59


def _parse_offset(text: str | None) -> timezone | None:
    match = _OFFSET.fullmatch(text.strip()) if text is not None else None
    if match is None:
        return None
    sign = -1 if match[1] == "-" else 1
    offset = sign * timedelta(hours=int(match[2]), minutes=int(match[3]))
    return timezone(offset) if abs(offset) <= _MAX_OFFSET else None
