from functools import cache

from eval.generator.q_about_entity import make_questions
from eval.generator.questions import (
    EVAL_SEEDS,
    MIN_PER_CATEGORY,
    Question,
    eval_worlds,
    person_name,
    poi_name,
    split_key,
    split_questions,
)
from eval.generator.world import World


@cache
def _worlds() -> tuple[World, ...]:
    return tuple(eval_worlds())


@cache
def _questions() -> tuple[Question, ...]:
    return tuple(make_questions(_worlds(), EVAL_SEEDS))


def _whole_word(name: str, text: str) -> bool:
    return f" {name} " in f" {text} "


def _poi_id_named(world: World, text: str) -> str | None:
    for poi in world.pois:
        if _whole_word(poi_name(poi.poi_id), text):
            return poi.poi_id
    return None


def _person_id_named(world: World, text: str) -> str | None:
    for person_id in world.personas:
        if _whole_word(person_name(person_id), text):
            return person_id
    return None


def test_gold_answer_matches_ground_truth() -> None:
    worlds = dict(zip(EVAL_SEEDS, _worlds(), strict=True))
    checked = 0
    for question in _questions():
        world = worlds[question.world_seed]
        if question.gold_kind == "person_set":
            poi_id = _poi_id_named(world, question.text)
            assert poi_id is not None
            expected = sorted(
                {p for ep in world.episodes if ep.poi_id == poi_id for p in ep.person_ids}
            )
        else:
            person_id = _person_id_named(world, question.text)
            assert person_id is not None
            expected = sorted({ep.poi_id for ep in world.episodes if person_id in ep.person_ids})
        assert list(question.gold) == expected
        checked += 1
    assert checked > 0


def test_question_count_is_at_least_100() -> None:
    assert len(_questions()) >= MIN_PER_CATEGORY


def test_split_has_no_shared_persona_or_month() -> None:
    dev, test = split_questions(_questions())
    assert dev and test
    assert {split_key(q) for q in dev}.isdisjoint({split_key(q) for q in test})


def test_question_ids_are_unique() -> None:
    ids = [q.question_id for q in _questions()]
    assert len(ids) == len(set(ids))


def test_every_gold_set_is_non_empty() -> None:
    assert all(len(q.gold) > 0 for q in _questions())
