import io
import os
from pathlib import Path

import pytest
from PIL import ExifTags, Image

from pixelpal.perception.id_docs import verhoeff_valid


class FakeKeyStore:
    """A key store that keeps the key in memory. A fake, not a mock: it really stores."""

    def __init__(self) -> None:
        self.key: str | None = None

    def get_key(self) -> str | None:
        return self.key

    def set_key(self, key_hex: str) -> None:
        self.key = key_hex


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep the developer's real PP_* variables and LOCALAPPDATA out of every test."""
    for name in [n for n in os.environ if n.startswith("PP_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))


@pytest.fixture
def key_store() -> FakeKeyStore:
    return FakeKeyStore()


def make_jpeg(
    taken: str | None = None,
    offset: str | None = None,
    gps_date: str | None = None,
    gps_time: tuple[float, float, float] | None = None,
) -> bytes:
    """A tiny fake JPEG (flat colour) with the EXIF tags given. No real photo is ever used."""
    exif = Image.Exif()
    exif_ifd, gps_ifd = exif.get_ifd(ExifTags.IFD.Exif), exif.get_ifd(ExifTags.IFD.GPSInfo)
    if taken is not None:
        exif_ifd[0x9003] = taken
    if offset is not None:
        exif_ifd[0x9011] = offset
    if gps_date is not None:
        gps_ifd[29] = gps_date
    if gps_time is not None:
        gps_ifd[7] = gps_time
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


def make_valid_aadhaar(prefix11: str) -> str:
    """Append the check digit that makes Verhoeff pass. Never write a valid number as a literal."""
    return next(prefix11 + d for d in "0123456789" if verhoeff_valid(prefix11 + d))
