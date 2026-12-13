import re
from collections.abc import Iterator

import pytest
from eval.generator.q_who_with import make_questions
from eval.generator.questions import (
    EVAL_SEEDS,
    MIN_PER_CATEGORY,
    Question,
    eval_worlds,
    poi_name,
    split_key,
    split_questions,
)

_RAW_ID_OR_HASH = re.compile(r"poi_\d|p_\d{2}|[0-9a-f]{64}")


@pytest.fixture(scope="module")
def questions() -> Iterator[list[Question]]:
    yield make_questions(eval_worlds())


def test_gold_answer_matches_ground_truth(questions: list[Question]) -> None:
    question = questions[0]
    world = eval_worlds()[EVAL_SEEDS.index(question.world_seed)]
    poi_id = next(p.poi_id for p in world.pois if poi_name(p.poi_id) in question.text)
    people = {
        person
        for episode in world.episodes
        if episode.poi_id == poi_id and episode.month == question.month
        for person in episode.person_ids
    }
    assert question.gold == tuple(sorted(people))


def test_question_count_is_at_least_100_when_all_worlds_used(questions: list[Question]) -> None:
    assert len(questions) >= MIN_PER_CATEGORY


def test_split_has_no_shared_persona_or_month_when_split_by_key(
    questions: list[Question],
) -> None:
    dev, test = split_questions(questions)
    assert dev and test
    assert {split_key(q) for q in dev}.isdisjoint({split_key(q) for q in test})


def test_question_ids_are_unique_when_three_phrasings_used(questions: list[Question]) -> None:
    ids = [q.question_id for q in questions]
    assert len(set(ids)) == len(ids)


def test_text_has_no_raw_id_or_photo_hash_when_question_is_built(
    questions: list[Question],
) -> None:
    assert all(not _RAW_ID_OR_HASH.search(q.text) for q in questions)
