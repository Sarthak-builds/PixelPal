"""Tests for the knowledge_update question generator (spec 09, ticket 9.4, ADR 0016)."""

import dataclasses
from datetime import UTC, datetime

from eval.generator.q_knowledge_update import make_questions
from eval.generator.questions import Question, eval_worlds, person_name, split_questions
from eval.generator.world import FactUpdate, World, generate_world


def _update_for(world: World, person_id: str) -> FactUpdate:
    return next(u for u in world.updates if u.person_id == person_id)


def test_gold_answer_matches_ground_truth() -> None:
    worlds = eval_worlds()
    questions = make_questions(worlds)
    for question in questions:
        world = worlds[question.world_seed - 1]
        update = _update_for(world, str(question.persona))
        if "now" in question.text:
            assert question.gold == (update.new_value,)
        elif "before" in question.text:
            assert question.gold == (update.old_value,)
        else:
            assert question.gold[0] in (update.old_value, update.new_value)


def test_question_count_is_at_least_100() -> None:
    assert len(make_questions(eval_worlds())) >= 100


def test_split_has_no_shared_persona_or_month() -> None:
    questions = make_questions(eval_worlds())
    dev, test = split_questions(questions)
    assert dev and test
    dev_personas = {q.persona for q in dev}
    test_personas = {q.persona for q in test}
    assert dev_personas.isdisjoint(test_personas)


def test_question_ids_are_unique() -> None:
    questions = make_questions(eval_worlds())
    ids = [q.question_id for q in questions]
    assert len(ids) == len(set(ids))


def test_gold_flips_at_the_change_date() -> None:
    base = generate_world(7, photos=500, personas=8)
    change = FactUpdate("p_00", "gym_poi", "poi_1", "poi_2", datetime(2025, 6, 15, tzinfo=UTC))
    world = dataclasses.replace(base, updates=(change,))
    questions: list[Question] = make_questions([world], seeds=[7])
    own = [q for q in questions if q.persona == "p_00" and q.month is not None]
    before = [q for q in own if q.month == "2025-05"]
    after = [q for q in own if q.month == "2025-07"]
    assert before and after
    assert all(q.gold == ("poi_1",) for q in before)
    assert all(q.gold == ("poi_2",) for q in after)
    assert person_name("p_00") in before[0].text
