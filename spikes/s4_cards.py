"""Spike S4: fake ID cards for OCR tests. Throwaway; fake data only, never real documents.

Every card is marked SPECIMEN, uses made-up names, and carries a number that FAILS
its checksum (Aadhaar-style numbers fail Verhoeff), so no card can match a real one.
"""
import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Verhoeff tables (public algorithm).
_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]

FONT_LATIN = "C:/Windows/Fonts/arial.ttf"
FONT_DEVANAGARI = "C:/Windows/Fonts/Nirmala.ttc"
FIRST = ["Asha", "Ravi", "Meera", "Kabir", "Isha", "Arjun", "Tara", "Dev"]
LAST = ["Testwala", "Samplekar", "Demoji", "Fakeman", "Mockdas", "Specimenrao"]
HINDI_LINE = "भारत सरकार"  # "Government of India"


def verhoeff_valid(number: str) -> bool:
    check = 0
    for i, ch in enumerate(reversed(number)):
        check = _D[check][_P[i % 8][int(ch)]]
    return check == 0


@dataclass(frozen=True)
class Card:
    path: Path
    kind: str  # "aadhaar" or "pan"
    photographed: bool
    fields: dict[str, str]  # expected strings: name, dob, number, watermark, [hindi]


def _fake_aadhaar(rng: random.Random) -> str:
    while True:
        digits = str(rng.randint(2, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(11))
        if not verhoeff_valid(digits):  # keep only numbers that FAIL the checksum
            return f"{digits[:4]} {digits[4:8]} {digits[8:]}"


def _fake_pan(rng: random.Random) -> str:
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ"
    five = "".join(rng.choice(letters) for _ in range(5))
    return f"{five}{rng.randint(1000, 9999)}{rng.choice(letters)}"


def _draw_card(card_fields: dict[str, str], kind: str) -> Image.Image:
    img = Image.new("RGB", (856, 540), (245, 240, 225))
    draw = ImageDraw.Draw(img)
    big = ImageFont.truetype(FONT_LATIN, 40)
    mid = ImageFont.truetype(FONT_LATIN, 32)
    hindi = ImageFont.truetype(FONT_DEVANAGARI, 36)
    draw.rectangle([10, 10, 845, 529], outline=(60, 60, 60), width=3)
    draw.text((40, 30), "SPECIMEN - NOT A REAL DOCUMENT", font=mid, fill=(170, 30, 30))
    title = "AADHAAR (FAKE)" if kind == "aadhaar" else "INCOME TAX DEPARTMENT (FAKE)"
    draw.text((40, 85), title, font=mid, fill=(20, 20, 20))
    if "hindi" in card_fields:
        draw.text((40, 130), card_fields["hindi"], font=hindi, fill=(20, 20, 20))
    draw.text((40, 200), card_fields["name"], font=big, fill=(10, 10, 10))
    draw.text((40, 270), "DOB: " + card_fields["dob"], font=mid, fill=(10, 10, 10))
    draw.text((40, 400), card_fields["number"], font=big, fill=(10, 10, 10))
    stamp = Image.new("RGBA", (856, 540), (0, 0, 0, 0))
    ImageDraw.Draw(stamp).text((120, 230), "SPECIMEN", font=ImageFont.truetype(FONT_LATIN, 150),
                               fill=(200, 0, 0, 40))
    return Image.alpha_composite(img.convert("RGBA"), stamp.rotate(25)).convert("RGB")


def _photograph(img: Image.Image, rng: random.Random) -> Image.Image:
    """Make a card look photographed: tilt, blur, dim, noise."""
    img = img.rotate(rng.uniform(-4, 4), expand=True, fillcolor=(90, 90, 90))
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.8, 1.6)))
    noise = Image.effect_noise(img.size, 18).convert("RGB")
    return Image.blend(img, noise, 0.08)


def make_cards(out_dir: Path, seed: int, count: int = 20) -> list[Card]:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    cards = []
    for i in range(count):
        kind = "aadhaar" if i % 2 == 0 else "pan"
        photographed = i % 4 >= 2  # half clean, half photographed
        fields = {
            "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            "dob": f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(1960, 2005)}",
            "number": _fake_aadhaar(rng) if kind == "aadhaar" else _fake_pan(rng),
            "watermark": "SPECIMEN",
        }
        if kind == "aadhaar":
            fields["hindi"] = HINDI_LINE
        img = _draw_card(fields, kind)
        if photographed:
            img = _photograph(img, rng)
        path = out_dir / f"card_{i:02d}_{kind}_{'photo' if photographed else 'clean'}.png"
        img.save(path)
        cards.append(Card(path, kind, photographed, fields))
    return cards
