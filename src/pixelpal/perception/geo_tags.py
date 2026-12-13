"""Read GPS and camera tags from the bytes of a photo (ADR 0018).

Pure: it gets bytes, not a path. Exact coordinates are private: nothing here logs them, and no
error text holds them.
"""

import io
import math
from typing import Any

from PIL import ExifTags, Image
from pydantic import BaseModel, ConfigDict

_MAKE, _MODEL = 0x010F, 0x0110
_LAT_REF, _LAT, _LON_REF, _LON = 1, 2, 3, 4
_SIGN = {"N": 1.0, "S": -1.0, "E": 1.0, "W": -1.0}


class GeoTags(BaseModel):
    model_config = ConfigDict(frozen=True)

    lat: float | None = None
    lon: float | None = None
    camera_make: str | None = None
    camera_model: str | None = None


def read_geo_tags(data: bytes) -> GeoTags:
    try:
        exif = Image.open(io.BytesIO(data)).getexif()
    except (OSError, ValueError):
        return GeoTags()  # not an image, or damaged
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    lat = _signed_degrees(gps.get(_LAT), gps.get(_LAT_REF), limit=90.0)
    lon = _signed_degrees(gps.get(_LON), gps.get(_LON_REF), limit=180.0)
    if lat is None or lon is None or (lat == 0.0 and lon == 0.0):
        lat = lon = None  # one half alone says nothing; (0, 0) is a camera default, not a place
    return GeoTags(
        lat=lat,
        lon=lon,
        camera_make=_clean_text(exif.get(_MAKE)),
        camera_model=_clean_text(exif.get(_MODEL)),
    )


def _clean_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.replace("\x00", "").strip()
    return text or None


def _signed_degrees(dms: Any, ref: Any, limit: float) -> float | None:
    """Degrees, minutes, seconds (three fractions) and N/S/E/W to one signed number."""
    sign = _SIGN.get(ref.strip().upper()) if isinstance(ref, str) else None
    if sign is None or not isinstance(dms, tuple) or len(dms) != 3:
        return None
    try:
        degrees, minutes, seconds = (float(part) for part in dms)
    except (ValueError, TypeError, ZeroDivisionError):
        return None  # a zero denominator
    value = degrees + minutes / 60 + seconds / 3600
    if not math.isfinite(value) or not 0.0 <= value <= limit:
        return None
    return round(sign * value, 7)
