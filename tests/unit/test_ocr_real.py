"""Real-engine check. Needs the `ocr` extra (uv sync --extra ocr). Run alone; CPU only."""

import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from pixelpal.config import Settings
from pixelpal.perception.ocr import RapidOcrEngine, read_text

pytestmark = pytest.mark.integration


def card_png(lines: list[str]) -> bytes:
    image = Image.new("RGB", (700, 80 + 70 * len(lines)), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=40)
    for i, line in enumerate(lines):
        draw.text((30, 40 + 70 * i), line, fill="black", font=font)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def squash(text: str) -> str:
    return "".join(text.split()).upper()


def test_real_engine_reads_text_when_photo_has_enough_boxes() -> None:
    engine = RapidOcrEngine(Settings())

    lines = read_text(
        engine, card_png(["SPECIMEN CARD", "Asha Rao", "Date 14 Nov 2026"]), min_boxes=3
    )

    found = squash("".join(lines))
    assert "SPECIMEN" in found, "SPECIMEN not read"  # never print the text itself
    assert "ASHARAO" in found, "name not read"


def test_real_engine_skips_recognition_when_photo_has_no_text() -> None:
    engine = RapidOcrEngine(Settings())
    blank = io.BytesIO()
    Image.new("RGB", (400, 300), (30, 120, 60)).save(blank, "PNG")

    assert read_text(engine, blank.getvalue(), min_boxes=3) == []
