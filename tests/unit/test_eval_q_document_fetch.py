import re

import pytest
from eval.generator.q_document_fetch import make_questions
from eval.generator.questions import (
    EVAL_SEEDS,
    MIN_PER_CATEGORY,
    eval_worlds,
    split_key,
    split_questions,
)
from eval.generator.world import World


@pytest.fixture(scope="module")
def worlds() -> list[World]:
    return eval_worlds()


@pytest.fixture(scope="module")
def questions(worlds: list[World]) -> list:
    return make_questions(worlds)


def _doc_type_in(text: str, world: World) -> str:
    types = {p.doc_type for p in world.photos if p.doc_type is not None}
    return next(t for t in sorted(types) if re.search(rf"\b{t}\b", text))


def test_gold_answer_matches_ground_truth(worlds: list[World], questions: list) -> None:
    by_seed = dict(zip(EVAL_SEEDS, worlds, strict=True))
    for q in questions:
        world = by_seed[q.world_seed]
        doc = _doc_type_in(q.text, world)
        is_monthly = " from " in q.text
        expected = sorted(
            p.content_id
            for p in world.photos
            if p.doc_type == doc and (not is_monthly or f"{p.taken_at_utc:%Y-%m}" == q.month)
        )
        assert q.gold_kind == "photo_set"
        assert list(q.gold) == expected
        assert expected


def test_question_count_is_at_least_100(questions: list) -> None:
    assert len(questions) >= MIN_PER_CATEGORY


def test_split_has_no_shared_persona_or_month(questions: list) -> None:
    dev, test = split_questions(questions)
    assert dev and test
    assert {split_key(q) for q in dev}.isdisjoint({split_key(q) for q in test})


def test_question_ids_are_unique(questions: list) -> None:
    assert len({q.question_id for q in questions}) == len(questions)


def test_text_has_no_full_id_number(worlds: list[World], questions: list) -> None:
    masked = {p.doc_masked_number for w in worlds for p in w.photos if p.doc_masked_number}
    for q in questions:
        assert not any(m in q.text for m in masked)
        assert not re.search(r"\d{12}", q.text)
