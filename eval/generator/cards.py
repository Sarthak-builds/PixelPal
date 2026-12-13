"""Fake ID cards for OCR and document tests (ADR 0016, spec 04, ticket 4.5).

Every card is fake: made-up names and dates, a diagonal `SPECIMEN` watermark, and numbers that
belong to no one. A valid Aadhaar number (Verhoeff) exists only in memory and in the rendered
pixels, so masking tests can find it. It is never written to a file as text. The ground truth
holds an opaque label per number, not the number. The same seed always gives the same bytes
(on one machine and font set).
"""

import io
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from pixelpal.perception.id_docs import verhoeff_valid

DocType = Literal["aadhaar", "pan", "passport", "driving_licence"]
Side = Literal["front", "back"]

DOC_TYPES: tuple[DocType, ...] = ("aadhaar", "pan", "passport", "driving_licence")
CARD_SIZE = (856, 540)
WATERMARK = "SPECIMEN"
GROUND_TRUTH_NAME = "cards_ground_truth.jsonl"

_FONT_FILE = "C:/Windows/Fonts/arial.ttf"
_FIRST = ["Asha", "Ravi", "Meera", "Kabir", "Isha", "Arjun", "Tara", "Dev"]
_LAST = ["Testwala", "Samplekar", "Demoji", "Fakeman", "Mockdas", "Specimenrao"]
_PAN_LETTERS = "ABCDEFGHJKLMNPRSTUVWXYZ"
_STATES = ["KA", "MH", "DL", "TN", "GJ"]
_TITLES: dict[DocType, str] = {
    "aadhaar": "AADHAAR (FAKE)",
    "pan": "INCOME TAX DEPARTMENT (FAKE)",
    "passport": "REPUBLIC OF INDIA PASSPORT (FAKE)",
    "driving_licence": "DRIVING LICENCE (FAKE)",
}
_NUMBER_CAPTION: dict[DocType, str] = {
    "aadhaar": "",
    "pan": "Permanent Account Number",
    "passport": "Passport No.",
    "driving_licence": "DL No.",
}


@dataclass(frozen=True)
class Noise:
    """How hard a card is to read. The default is a clean, easy card."""

    blur: float = 0.0  # gaussian radius in pixels
    rotation: float = 0.0  # degrees
    jpeg_quality: int | None = None  # None keeps a lossless PNG

    def label(self) -> str:
        if self == EASY:
            return "easy"
        return f"blur{self.blur:g}_rot{self.rotation:g}_q{self.jpeg_quality}"


EASY = Noise()
HARD = Noise(blur=1.2, rotation=3.0, jpeg_quality=35)


@dataclass(frozen=True, repr=False)
class Card:
    doc_type: DocType
    side: Side
    number_label: str  # opaque id of the number, shared by front and back
    noise: str
    filename: str
    data: bytes  # encoded image: PNG, or JPEG when noise sets a quality
    number: str = field(compare=False)  # raw fake number, memory only. Never log or write it.

    def __repr__(self) -> str:  # keeps the number out of failure output
        return f"Card({self.doc_type}, {self.side}, {self.number_label}, {self.filename})"


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(_FONT_FILE, size)
    except OSError:
        return ImageFont.load_default(size)  # bundled font, so other machines still render


def _aadhaar_number(rng: random.Random, *, valid: bool) -> str:
    prefix = str(rng.randint(2, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(10))
    # The check digit is computed, so no valid number appears as a literal anywhere in code.
    digit = next(d for d in "0123456789" if verhoeff_valid(prefix + d) == valid)
    return prefix + digit


def _number(rng: random.Random, doc_type: DocType, *, aadhaar_valid: bool) -> str:
    if doc_type == "aadhaar":
        return _aadhaar_number(rng, valid=aadhaar_valid)
    if doc_type == "pan":
        five = "".join(rng.choice(_PAN_LETTERS) for _ in range(5))
        return f"{five}{rng.randint(1000, 9999)}{rng.choice(_PAN_LETTERS)}"
    if doc_type == "passport":
        return f"{rng.choice(_PAN_LETTERS)}{rng.randint(1000000, 9999999)}"
    state, year = rng.choice(_STATES), rng.randint(2005, 2022)
    return f"{state}{rng.randint(1, 60):02d} {year}{rng.randint(1000000, 9999999)}"


def _shown(doc_type: DocType, number: str) -> str:
    if doc_type == "aadhaar":
        return f"{number[:4]} {number[4:8]} {number[8:]}"
    return number


def card_lines(card: Card) -> list[str]:
    """The text drawn on a card (name and date are left out: the eval does not read them)."""
    lines = ["NOT A REAL DOCUMENT", _TITLES[card.doc_type]]
    if card.side == "back":
        lines.append("Address: 1 Test Lane, Sampletown")
    caption = _NUMBER_CAPTION[card.doc_type]
    if caption and card.side == "front":
        lines.append(caption)
    lines.append(_shown(card.doc_type, card.number))
    return lines


def _draw(
    doc_type: DocType, side: Side, number: str, name: str, dob: str, *, watermark: bool
) -> Image.Image:
    img = Image.new("RGB", CARD_SIZE, (245, 240, 225))
    draw = ImageDraw.Draw(img)
    big, mid = _font(40), _font(32)
    draw.rectangle([10, 10, 845, 529], outline=(60, 60, 60), width=3)
    draw.text((40, 30), "NOT A REAL DOCUMENT", font=mid, fill=(170, 30, 30))
    draw.text((40, 85), _TITLES[doc_type], font=mid, fill=(20, 20, 20))
    if side == "front":
        draw.text((40, 200), name, font=big, fill=(10, 10, 10))
        draw.text((40, 270), "DOB: " + dob, font=mid, fill=(10, 10, 10))
    else:
        draw.text((40, 200), "Address: 1 Test Lane, Sampletown", font=mid, fill=(10, 10, 10))
    caption = _NUMBER_CAPTION[doc_type]
    if caption and side == "front":
        draw.text((40, 350), caption, font=mid, fill=(20, 20, 20))
    draw.text((40, 400), _shown(doc_type, number), font=big, fill=(10, 10, 10))
    return _watermarked(img) if watermark else img


def _watermarked(img: Image.Image) -> Image.Image:
    stamp = Image.new("RGBA", CARD_SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(stamp).text((120, 230), WATERMARK, font=_font(150), fill=(200, 0, 0, 70))
    return Image.alpha_composite(img.convert("RGBA"), stamp.rotate(25)).convert("RGB")


def _degrade(img: Image.Image, noise: Noise) -> bytes:
    if noise.rotation:
        img = img.rotate(noise.rotation, expand=True, fillcolor=(90, 90, 90))
    if noise.blur:
        img = img.filter(ImageFilter.GaussianBlur(noise.blur))
    buffer = io.BytesIO()
    if noise.jpeg_quality is None:
        img.save(buffer, "PNG")
    else:
        img.save(buffer, "JPEG", quality=noise.jpeg_quality)
    return buffer.getvalue()


def _entity_cards(
    index: int,
    doc_type: DocType,
    rng: random.Random,
    noise: Noise,
    *,
    watermark: bool,
    aadhaar_valid: bool,
) -> list[Card]:
    number = _number(rng, doc_type, aadhaar_valid=aadhaar_valid)
    name = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
    dob = f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(1960, 2005)}"
    sides: tuple[Side, ...] = ("front", "back") if doc_type == "aadhaar" else ("front",)
    ext = "png" if noise.jpeg_quality is None else "jpg"
    label = f"n{index:03d}"
    return [
        Card(
            doc_type,
            side,
            label,
            noise.label(),
            f"card_{label}_{doc_type}_{side}.{ext}",
            _degrade(_draw(doc_type, side, number, name, dob, watermark=watermark), noise),
            number,
        )
        for side in sides
    ]


def generate_cards(
    seed: int,
    entities: int,
    *,
    noise: Noise = EASY,
    watermark: bool = True,
    aadhaar_valid: bool = True,
) -> list[Card]:
    """One entity is one number. Aadhaar gives a front and a back card, the rest one card.

    Types rotate in `DOC_TYPES` order. `watermark=False` exists only so a test can prove the
    watermark is drawn; real eval runs keep it on.
    """
    rng = random.Random(seed)  # local generator: no global state
    cards: list[Card] = []
    for index in range(entities):
        doc_type = DOC_TYPES[index % len(DOC_TYPES)]
        cards += _entity_cards(
            index, doc_type, rng, noise, watermark=watermark, aadhaar_valid=aadhaar_valid
        )
    return cards


def write_cards(cards: list[Card], out_dir: Path) -> Path:
    """Write the images and the ground truth. Returns the ground-truth path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    for card in cards:
        (out_dir / card.filename).write_bytes(card.data)
        lines.append(
            json.dumps(
                {
                    "file": card.filename,
                    "doc_type": card.doc_type,
                    "number_hmac_label": card.number_label,
                    "side": card.side,
                    "noise": card.noise,
                }
            )
        )
    path = out_dir / GROUND_TRUTH_NAME
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
