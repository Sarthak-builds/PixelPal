import io

from conftest import make_jpeg
from PIL import Image

from pixelpal.perception.thumbs import make_thumbnail  # also registers the HEIC opener


def test_thumbnail_has_no_gps_when_source_has_gps() -> None:
    source = make_jpeg(taken="2026:11:14 18:30:05", gps_date="2026:11:14", gps_time=(13, 0, 5))

    thumb = Image.open(io.BytesIO(make_thumbnail(source)))

    assert len(thumb.getexif()) == 0
    assert "exif" not in thumb.info


def test_thumbnail_fits_in_256_pixels_when_source_is_larger() -> None:
    big = io.BytesIO()
    Image.new("RGB", (1000, 500), "red").save(big, "JPEG")

    thumb = Image.open(io.BytesIO(make_thumbnail(big.getvalue())))

    assert thumb.size == (256, 128)


def test_thumbnail_is_made_when_source_is_heic() -> None:
    heic = io.BytesIO()
    Image.new("RGB", (600, 300), "blue").save(heic, "HEIF")  # pillow-heif registers the format

    thumb = Image.open(io.BytesIO(make_thumbnail(heic.getvalue())))

    assert thumb.format == "JPEG"
    assert thumb.size == (256, 128)
