"""Read the EXIF tags that `resolve_time` needs, from the bytes of a photo (ADR 0007, 0008).

Pure: it gets bytes, not a path, and touches no file. A photo with no EXIF gives an empty result.
"""

import io

from PIL import ExifTags, Image

_EXIF_TAGS = {0x9003: "DateTimeOriginal", 0x9011: "OffsetTimeOriginal"}
_GPS_DATE = 29  # GPSDateStamp
_GPS_TIME = 7  # GPSTimeStamp: hours, minutes, seconds as three fractions


def read_exif_tags(data: bytes) -> dict[str, str]:
    try:
        exif = Image.open(io.BytesIO(data)).getexif()
    except (OSError, ValueError):
        return {}  # not an image, or damaged: no tags (UnidentifiedImageError is an OSError)
    tags = {
        name: str(value)
        for tag, name in _EXIF_TAGS.items()
        if (value := exif.get_ifd(ExifTags.IFD.Exif).get(tag)) is not None
    }
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    if _GPS_DATE in gps and _GPS_TIME in gps:
        hours, minutes, seconds = (int(part) for part in gps[_GPS_TIME])
        tags["GPSDateStamp"] = str(gps[_GPS_DATE])
        tags["GPSTimeStamp"] = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return tags
