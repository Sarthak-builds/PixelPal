from typing import Any

import pytest
from conftest import make_jpeg
from PIL.TiffImagePlugin import IFDRational

from pixelpal.perception.geo_tags import GeoTags, read_geo_tags


def test_gps_read_when_exif_has_gps() -> None:
    data = make_jpeg(
        gps_lat=((12.0, 30.0, 36.0), "N"),
        gps_lon=((77.0, 15.0, 0.0), "W"),
        make="FakeCam",
        model="FC-1",
    )

    tags = read_geo_tags(data)

    assert tags.lat == 12.51
    assert tags.lon == -77.25
    assert tags.camera_make == "FakeCam"
    assert tags.camera_model == "FC-1"


def test_no_gps_stored_when_tags_missing() -> None:
    tags = read_geo_tags(make_jpeg(make="FakeCam"))

    assert tags.lat is None
    assert tags.lon is None
    assert tags.camera_make == "FakeCam"
    assert tags.camera_model is None
    assert read_geo_tags(b"not a photo") == GeoTags()


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (((0.0, 0.0, 0.0), "N"), ((0.0, 0.0, 0.0), "E")),  # the (0, 0) camera default
        (((95.0, 0.0, 0.0), "N"), ((10.0, 0.0, 0.0), "E")),  # latitude out of range
        (((10.0, 0.0, 0.0), "N"), ((181.0, 0.0, 0.0), "E")),  # longitude out of range
        (((10.0, 0.0, 0.0), "X"), ((10.0, 0.0, 0.0), "E")),  # unknown reference
        (((IFDRational(1, 0), 0.0, 0.0), "N"), ((10.0, 0.0, 0.0), "E")),  # zero denominator
        (((10.0, 0.0, 0.0), "N"), None),  # one half only
    ],
)
def test_no_gps_stored_when_values_are_unusable(
    lat: tuple[tuple[Any, ...], str], lon: tuple[tuple[Any, ...], str] | None
) -> None:
    tags = read_geo_tags(make_jpeg(gps_lat=lat, gps_lon=lon))

    assert (tags.lat, tags.lon) == (None, None)
