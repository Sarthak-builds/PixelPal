from conftest import make_jpeg

from pixelpal.perception.exif_tags import read_exif_tags


def test_tags_returned_as_text_when_jpeg_has_exif() -> None:
    data = make_jpeg(
        taken="2026:11:14 18:30:05",
        offset="+05:30",
        gps_date="2026:11:14",
        gps_time=(13.0, 0.0, 4.0),
    )

    assert read_exif_tags(data) == {
        "DateTimeOriginal": "2026:11:14 18:30:05",
        "OffsetTimeOriginal": "+05:30",
        "GPSDateStamp": "2026:11:14",
        "GPSTimeStamp": "13:00:04",
    }


def test_no_tags_returned_when_jpeg_has_no_exif() -> None:
    assert read_exif_tags(make_jpeg()) == {}


def test_no_tags_returned_when_bytes_are_not_an_image() -> None:
    assert read_exif_tags(b"this is not a photo") == {}
    assert read_exif_tags(make_jpeg(taken="2026:11:14 18:30:05")[:20]) == {}  # cut off
