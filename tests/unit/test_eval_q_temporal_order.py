from datetime import datetime

from eval.generator.q_temporal_order import make_questions
from eval.generator.questions import (
    EVAL_SEEDS,
    Question,
    eval_worlds,
    person_name,
    poi_name,
    split_questions,
)
from eval.generator.world import World


def _worlds_by_seed() -> dict[int, World]:
    return dict(zip(EVAL_SEEDS, eval_worlds(), strict=True))


def _questions() -> list[Question]:
    return make_questions(eval_worlds(), EVAL_SEEDS)


def _poi_start(world: World, poi_id: str) -> datetime:
    return min(e.start_utc for e in world.episodes if e.poi_id == poi_id)


def _person_start(world: World, person_id: str) -> datetime:
    return min(e.start_utc for e in world.episodes if person_id in e.person_ids)


def _ids_in_text_order(text: str, world: World) -> list[str]:
    names = {poi_name(p.poi_id): p.poi_id for p in world.pois}
    names.update({person_name(p): p for p in world.personas})
    hits = sorted((text.index(name), entity) for name, entity in names.items() if name in text)
    return [entity for _, entity in hits]


def _expected_gold(text: str, world: World) -> tuple[str, ...]:
    """Recomputed from the episodes, not from the generator code under test."""
    ids = _ids_in_text_order(text, world)
    if text.startswith("did I go to"):
        before = _poi_start(world, ids[0]) < _poi_start(world, ids[1])
        return ("yes",) if before else ("no",)
    if text.startswith("which came first"):
        return (min(ids, key=lambda p: _poi_start(world, p)),)
    return (min(ids, key=lambda p: _person_start(world, p)),)


def test_gold_answer_matches_ground_truth() -> None:
    worlds = _worlds_by_seed()
    for question in _questions():
        assert question.gold == _expected_gold(question.text, worlds[question.world_seed])


def test_question_count_is_at_least_100() -> None:
    assert len(_questions()) >= 100


def test_split_has_no_shared_persona_or_month() -> None:
    dev, test = split_questions(_questions())
    assert dev and test
    assert {q.month for q in dev}.isdisjoint({q.month for q in test})
    assert {q.persona for q in dev} - {None} == set()
    assert {q.persona for q in test} - {None} == set()


def test_question_ids_are_unique() -> None:
    questions = _questions()
    assert len({q.question_id for q in questions}) == len(questions)


def test_no_pair_uses_the_same_entity_twice() -> None:
    all_names = {poi_name(f"poi_{i}") for i in range(8)} | {
        person_name(f"p_{i:02d}") for i in range(8)
    }
    for question in _questions():
        assert len({n for n in all_names if n in question.text}) == 2, question.text
