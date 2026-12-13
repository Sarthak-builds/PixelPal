import io
import re
from pathlib import Path

from eval.recall import RecallResult, format_report, make_cards, render_card, run_recall
from PIL import Image

from pixelpal.perception.id_docs import verhoeff_valid


def test_cards_are_deterministic_and_unique_when_seed_fixed() -> None:
    first = make_cards(seed=3, count=40)
    assert first == make_cards(seed=3, count=40)
    assert len({c.keyword for c in first}) == 40  # one unique query word per card


def test_card_numbers_fail_checksum_when_cards_are_made() -> None:
    for card in make_cards(seed=3, count=40):
        for line in card.lines:
            digits = re.sub(r"\D", "", line)
            if len(digits) == 12:
                assert not verhoeff_valid(digits)  # fake numbers are never valid


def test_card_image_is_a_png_with_specimen_text_when_rendered() -> None:
    card = make_cards(seed=3, count=1)[0]

    image = Image.open(io.BytesIO(render_card(card)))

    assert image.format == "PNG"
    assert "SPECIMEN" in card.lines


def test_fts_recall_is_full_when_every_card_has_a_unique_word(tmp_path: Path) -> None:
    result = run_recall(tmp_path, seed=1, count=30)

    assert result.cards == 30
    assert result.recall_fts == 1.0  # a unique word must find its own card in the top 10


def test_report_names_unmeasured_arm_when_formatted() -> None:
    result = RecallResult(cards=30, seed=1, recall_fts=1.0, recall_hybrid_fake=0.5)

    text = format_report(result, git_sha="abc1234")

    assert "recall@10" in text
    assert "not measured" in text  # real image vectors were not run
    assert "abc1234" in text
