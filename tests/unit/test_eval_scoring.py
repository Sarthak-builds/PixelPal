"""Per-question scoring for the arm runs (ADR 0016, spec 09, ticket 9.6). Pure, no model, no DB."""

from eval.baseline_a0 import ArmAnswer
from eval.generator.questions import Question
from eval.scoring import score_answer


def _question(category: str, gold_kind: str, gold: tuple[str, ...]) -> Question:
    return Question(
        question_id=f"{category}-1-0",
        category=category,
        text="synthetic question",
        gold_kind=gold_kind,  # type: ignore[arg-type]
        gold=gold,
        world_seed=1,
        persona=None,
        month="2025-03",
    )


def _answer(
    *,
    person_ids: tuple[str, ...] = (),
    poi_ids: tuple[str, ...] = (),
    photo_ids: tuple[str, ...] = (),
    count: int = 0,
    datetime_iso: str | None = None,
    text: str = "",
    abstained: bool = False,
) -> ArmAnswer:
    return ArmAnswer(
        photo_ids=photo_ids,
        person_ids=person_ids,
        poi_ids=poi_ids,
        count=count,
        datetime_iso=datetime_iso,
        text=text,
        abstained=abstained,
    )


def test_jaccard_score_when_sets_overlap() -> None:
    question = _question("who_with", "person_set", ("p_00", "p_01"))
    answer = _answer(person_ids=("p_00", "p_02"))

    assert score_answer(question, answer) == 1 / 3


def test_count_is_exact_match() -> None:
    question = _question("count", "count", ("3",))

    assert score_answer(question, _answer(count=3)) == 1.0
    assert score_answer(question, _answer(count=4)) == 0.0


def test_when_last_matches_on_utc_date() -> None:
    question = _question("when_last", "datetime", ("2026-03-04T23:30:00+00:00",))

    assert score_answer(question, _answer(datetime_iso="2026-03-04 23:45:00")) == 1.0
    assert score_answer(question, _answer(datetime_iso="2026-03-05 00:10:00")) == 0.0


def test_abstention_scores_one_when_arm_abstains() -> None:
    question = _question("abstention", "none", ())

    assert score_answer(question, _answer(abstained=True)) == 1.0


def test_abstained_answer_scores_zero_when_gold_exists() -> None:
    question = _question("count", "count", ("3",))

    assert score_answer(question, _answer(count=3, abstained=True)) == 0.0


def test_missing_kind_scores_zero() -> None:
    question = _question("when_last", "datetime", ("2026-03-04T23:30:00+00:00",))

    assert score_answer(question, _answer(datetime_iso=None)) == 0.0


def test_text_matches_gold_when_answer_names_it() -> None:
    question = _question("knowledge_update", "text", ("Bean Cafe",))

    assert score_answer(question, _answer(text="You were at bean cafe in March.")) == 1.0
    assert score_answer(question, _answer(text="You were at the Sea Mall.")) == 0.0
