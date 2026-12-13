from datetime import UTC, datetime, timedelta

import pytest
from eval.generator.q_when_last import make_questions
from eval.generator.questions import (
    EVAL_SEEDS,
    MIN_PER_CATEGORY,
    eval_worlds,
    poi_name,
    split_key,
    split_questions,
)
from eval.generator.world import World


@pytest.fixture(scope="module")
def worlds_by_seed() -> dict[int, World]:
    return dict(zip(EVAL_SEEDS, eval_worlds(), strict=True))


def test_gold_answer_matches_ground_truth(worlds_by_seed: dict[int, World]) -> None:
    questions = make_questions(list(worlds_by_seed.values()))
    for question in questions:
        world = worlds_by_seed[question.world_seed]
        assert question.persona is not None
        assert question.gold == _expected_gold(world, question.persona, question.text)


def test_question_count_is_at_least_100() -> None:
    assert len(make_questions(eval_worlds())) >= MIN_PER_CATEGORY


def test_split_has_no_shared_persona_or_month() -> None:
    dev, test = split_questions(make_questions(eval_worlds()))
    dev_keys = {split_key(q) for q in dev}
    test_keys = {split_key(q) for q in test}
    assert dev and test
    assert dev_keys.isdisjoint(test_keys)


def test_question_ids_are_unique() -> None:
    ids = [q.question_id for q in make_questions(eval_worlds())]
    assert len(ids) == len(set(ids))


def test_gold_is_iso_utc_datetime() -> None:
    for question in make_questions(eval_worlds()):
        assert question.gold_kind == "datetime"
        (gold,) = question.gold
        parsed = datetime.fromisoformat(gold)
        assert parsed.utcoffset() == timedelta(0)
        assert parsed.tzinfo is not None and parsed.tzinfo.utcoffset(None) == timedelta(0)
        assert parsed == parsed.astimezone(UTC)
        assert gold == parsed.isoformat()


def _expected_gold(world: World, persona: str, text: str) -> tuple[str, ...]:
    """Independent check: the gold is the latest end of an episode with this person (and POI)."""
    marker = " at "
    if marker not in text:
        return (world.last_seen[persona].isoformat(),)
    poi_id = next(p.poi_id for p in world.pois if poi_name(p.poi_id) in text)
    ends = [e.end_utc for e in world.episodes if e.poi_id == poi_id and persona in e.person_ids]
    return (max(ends).isoformat(),)
