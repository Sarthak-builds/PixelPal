import io
import json
import re
from pathlib import Path

import numpy as np
from eval.generator.cards import EASY, HARD, generate_cards, write_cards
from PIL import Image

from pixelpal.perception.id_docs import verhoeff_valid


def test_generator_is_deterministic_when_seed_fixed() -> None:
    a = generate_cards(seed=5, entities=4)
    b = generate_cards(seed=5, entities=4)
    c = generate_cards(seed=6, entities=4)

    assert [x.data for x in a] == [x.data for x in b]
    assert [x.data for x in a] != [x.data for x in c]


def _pixels(data: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=int)


def test_card_has_specimen_watermark() -> None:
    marked = generate_cards(seed=3, entities=4)
    plain = generate_cards(seed=3, entities=4, watermark=False)

    for with_mark, without in zip(marked, plain, strict=True):
        diff = _pixels(with_mark.data) - _pixels(without.data)
        changed = np.abs(diff).sum(axis=2) > 0
        assert changed.sum() > 2000  # a large diagonal stamp, not a stray pixel
        assert diff[changed][:, 0].mean() > diff[changed][:, 2].mean()  # a red stamp


def test_aadhaar_front_and_back_share_one_label_when_generated() -> None:
    cards = generate_cards(seed=1, entities=4)
    aadhaar = [c for c in cards if c.doc_type == "aadhaar"]

    assert [c.side for c in aadhaar] == ["front", "back"]
    assert aadhaar[0].number == aadhaar[1].number
    assert aadhaar[0].number_label == aadhaar[1].number_label
    assert verhoeff_valid(aadhaar[0].number)


def test_numbers_follow_patterns_when_generated() -> None:
    cards = {c.doc_type: c.number for c in generate_cards(seed=2, entities=4) if c.side == "front"}

    assert re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", cards["pan"])
    assert re.fullmatch(r"[A-Z][0-9]{7}", cards["passport"])
    assert re.fullmatch(r"[A-Z]{2}[0-9]{2} [0-9]{11}", cards["driving_licence"])


def test_noise_changes_pixels_and_format_when_set() -> None:
    easy = generate_cards(seed=4, entities=1, noise=EASY)[0]
    hard = generate_cards(seed=4, entities=1, noise=HARD)[0]

    assert easy.data[:4] == b"\x89PNG"
    assert hard.data[:2] == b"\xff\xd8"  # JPEG
    assert hard.filename.endswith(".jpg")
    assert Image.open(io.BytesIO(hard.data)).size != Image.open(io.BytesIO(easy.data)).size


def test_ground_truth_holds_no_number_when_written(tmp_path: Path) -> None:
    cards = generate_cards(seed=7, entities=4)

    path = write_cards(cards, tmp_path)

    text = path.read_text(encoding="utf-8")
    rows = [json.loads(line) for line in text.splitlines()]
    assert len(rows) == len(cards) == 5
    assert set(rows[0]) == {"file", "doc_type", "number_hmac_label", "side", "noise"}
    for card in cards:
        assert card.number.replace(" ", "") not in text.replace(" ", "")
        assert (tmp_path / card.filename).read_bytes() == card.data
