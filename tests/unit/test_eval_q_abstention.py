import re
from collections.abc import Iterator

import pytest
from eval.generator.q_abstention import (
    ABSENT_DOC_TYPES,
    UNKNOWN_PERSONS,
    UNKNOWN_POIS,
    make_questions,
)
from eval.generator.questions import (
    MIN_PER_CATEGORY,
    Question,
    eval_worlds,
    person_name,
    poi_name,
    split_key,
    split_questions,
)
from eval.generator.world import World

_MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_MONTH_TEXT = re.compile(r"\b(" + "|".join(_MONTH_NAMES) + r") (\d{4})\b")


@pytest.fixture(scope="module")
def worlds() -> Iterator[list[World]]:
    yield eval_worlds()


@pytest.fixture(scope="module")
def questions(worlds: list[World]) -> Iterator[list[Question]]:
    yield make_questions(worlds)


def test_gold_is_none_for_every_question(questions: list[Question]) -> None:
    assert all(q.gold_kind == "none" and q.gold == () for q in questions)


def test_question_count_is_at_least_100_when_all_worlds_used(questions: list[Question]) -> None:
    assert len(questions) >= MIN_PER_CATEGORY


def test_split_has_no_shared_persona_or_month_when_split_by_key(
    questions: list[Question],
) -> None:
    dev, test = split_questions(questions)
    assert dev and test
    assert {split_key(q) for q in dev}.isdisjoint({split_key(q) for q in test})
    assert len({q.month for q in questions}) >= 9


def test_question_ids_are_unique_when_all_worlds_used(questions: list[Question]) -> None:
    ids = [q.question_id for q in questions]
    assert len(set(ids)) == len(ids)


def test_unknown_names_do_not_appear_in_the_world_when_checked_against_name_lists() -> None:
    known_people = {person_name(f"p_{i:02d}") for i in range(8)}
    known_pois = {poi_name(f"poi_{i}") for i in range(8)}
    assert known_people.isdisjoint(UNKNOWN_PERSONS)
    assert known_pois.isdisjoint(UNKNOWN_POIS)


def test_absent_doc_types_are_not_in_the_world_when_all_photos_checked(
    worlds: list[World],
) -> None:
    held = {p.doc_type for world in worlds for p in world.photos}
    assert held.isdisjoint(ABSENT_DOC_TYPES)


def test_months_are_outside_the_world_range_when_text_uses_a_month(
    worlds: list[World], questions: list[Question]
) -> None:
    keys = [p.taken_at_utc.strftime("%Y-%m") for world in worlds for p in world.photos]
    first, last = min(keys), max(keys)
    for question in questions:
        for name, year in _MONTH_TEXT.findall(question.text):
            key = f"{year}-{_MONTH_NAMES.index(name) + 1:02d}"
            assert key < first or key > last, question.text
