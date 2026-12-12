from pathlib import Path

import pytest
from s4_cards import Card, make_cards, verhoeff_valid
from s4_ocr import number_found, read_lines


def test_card_numbers_fail_checksum_when_cards_are_generated(tmp_path: Path) -> None:
    cards = make_cards(tmp_path, seed=1, count=20)

    aadhaar_numbers = [c.fields["number"] for c in cards if c.kind == "aadhaar"]

    assert aadhaar_numbers, "expected at least one Aadhaar-style card"
    # Spec security note: test documents have invalid checksums, so they cannot be real.
    assert not any(verhoeff_valid(n.replace(" ", "")) for n in aadhaar_numbers)


def test_verhoeff_accepts_known_valid_number_when_checked() -> None:
    # 2363 is a known valid Verhoeff example (worked example from the algorithm's
    # standard test vectors: 236 + check digit 3), independent of our generator.
    assert verhoeff_valid("2363")
    assert not verhoeff_valid("2364")


def test_cards_are_marked_specimen_when_generated(tmp_path: Path) -> None:
    cards = make_cards(tmp_path, seed=2, count=4)

    assert all(isinstance(c, Card) and c.path.exists() for c in cards)
    assert all("SPECIMEN" in c.fields["watermark"] for c in cards)


@pytest.mark.integration
@pytest.mark.parametrize("engine", ["rapidocr", "paddleocr"])
def test_ocr_reads_specimen_number_when_card_is_clean(engine: str, tmp_path: Path) -> None:
    clean = [c for c in make_cards(tmp_path, seed=3, count=8) if not c.photographed]

    lines = read_lines(engine, clean[0].path)

    # Boolean only: raw OCR text must not reach test output (ADR 0009), even for fake cards.
    assert number_found(clean[0], lines)
