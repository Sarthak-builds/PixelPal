import re

from eval.generator.q_count import make_questions
from eval.generator.questions import (
    EVAL_SEEDS,
    Question,
    eval_worlds,
    poi_name,
    split_questions,
)
from eval.generator.world import World

_YEAR_SUFFIX = re.compile(r" in (\d{4})$")
_MAX_ZERO_SHARE = 0.15


def _truth(world: World, question: Question) -> int:
    """Recount from the raw episodes; the test must not reuse the generator's own counting."""
    year = _YEAR_SUFFIX.search(question.text)
    prefix = year.group(1) if year else question.month
    assert prefix is not None
    episodes = [e for e in world.episodes if e.month.startswith(prefix)]
    if question.persona is not None:
        return sum(question.persona in e.person_ids for e in episodes)
    poi_id = next(p.poi_id for p in world.pois if poi_name(p.poi_id) in question.text)
    return sum(e.poi_id == poi_id for e in episodes)


def test_gold_answer_matches_ground_truth_when_question_is_built() -> None:
    worlds = eval_worlds()
    by_seed = dict(zip(EVAL_SEEDS, worlds, strict=True))
    for question in make_questions(worlds):
        expected = _truth(by_seed[question.world_seed], question)
        assert question.gold == (str(expected),)


def test_question_count_is_at_least_100_when_eval_worlds_are_used() -> None:
    assert len(make_questions(eval_worlds())) >= 100


def test_split_has_no_shared_persona_or_month_when_split_by_key() -> None:
    dev, test = split_questions(make_questions(eval_worlds()))
    dev_personas = {q.persona for q in dev} - {None}
    test_personas = {q.persona for q in test} - {None}
    assert dev_personas.isdisjoint(test_personas)
    dev_months = {q.month for q in dev if q.persona is None}
    test_months = {q.month for q in test if q.persona is None}
    assert dev_months.isdisjoint(test_months)


def test_question_ids_are_unique_when_built_from_eval_worlds() -> None:
    ids = [q.question_id for q in make_questions(eval_worlds())]
    assert len(ids) == len(set(ids))


def test_zero_answers_are_a_small_share_when_built_from_eval_worlds() -> None:
    questions = make_questions(eval_worlds())
    zeros = sum(q.gold == ("0",) for q in questions)
    assert 0 < zeros <= _MAX_ZERO_SHARE * len(questions)
