from datetime import UTC, datetime

from pixelpal.query.normalize import normalize
from pixelpal.query.runner import run_stages
from pixelpal.query.types import QueryState


def test_runner_merges_partial_dicts_in_order() -> None:
    def first(state: QueryState) -> dict[str, object]:
        return {"text": state["raw"].upper()}

    def second(state: QueryState) -> dict[str, object]:
        return {"intent": "find_photos", "text": state["text"] + "!"}

    state = run_stages({"raw": "hi", "now": datetime(2026, 12, 13, tzinfo=UTC)}, [first, second])

    assert state["text"] == "HI!" and state["intent"] == "find_photos" and state["raw"] == "hi"


def test_runner_does_not_change_the_input_state() -> None:
    start: QueryState = {"raw": "a"}

    run_stages(start, [lambda s: {"text": "b"}])

    assert start == {"raw": "a"}


def test_normalize_applies_nfkc_and_lowercase() -> None:
    assert normalize("ＡＢＣ  Photos") == "abc photos"


def test_normalize_strips_possessives() -> None:
    assert normalize("Asha's photos and Ravi’s trip") == "asha photos and ravi trip"


def test_normalize_maps_hinglish_function_words() -> None:
    assert normalize("mere saath kaun tha") == "my with who tha"
    assert normalize("pichle hafte kitne photos") == "last week how many photos"


def test_normalize_keeps_ambiguous_word_kal() -> None:
    assert normalize("kal ki photos") == "kal ki photos"
