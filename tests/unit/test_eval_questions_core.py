from eval.generator.questions import Question, split_key, split_questions


def _q(i: int, persona: str | None, month: str | None) -> Question:
    return Question(f"c-1-{i}", "c", "t", "none", (), 1, persona, month)


def test_split_has_no_shared_key_when_questions_share_personas() -> None:
    qs = [_q(i, f"p{i % 6}", "2026-01") for i in range(60)]
    dev, test = split_questions(qs)
    assert dev and test
    assert {split_key(q) for q in dev}.isdisjoint({split_key(q) for q in test})


def test_split_uses_month_when_no_persona() -> None:
    qs = [_q(i, None, f"2026-{i % 9 + 1:02d}") for i in range(45)]
    dev, test = split_questions(qs)
    assert {q.month for q in dev}.isdisjoint({q.month for q in test})


def test_split_is_stable_when_called_twice() -> None:
    qs = [_q(i, f"p{i % 6}", None) for i in range(30)]
    assert split_questions(qs) == split_questions(qs)


def test_names_are_distinct_when_eight_ids_are_used() -> None:
    from eval.generator.questions import person_name, poi_name

    assert len({person_name(f"p_{i:02d}") for i in range(8)}) == 8
    assert len({poi_name(f"poi_{i}") for i in range(8)}) == 8


def test_every_category_has_at_least_100_questions_when_all_are_built() -> None:
    from collections import Counter

    from eval.generator.questions import CATEGORIES, MIN_PER_CATEGORY, all_questions

    counts = Counter(q.category for q in all_questions())
    assert set(counts) == set(CATEGORIES)
    assert min(counts.values()) >= MIN_PER_CATEGORY


def test_question_ids_are_unique_across_categories() -> None:
    from eval.generator.questions import all_questions

    ids = [q.question_id for q in all_questions()]
    assert len(ids) == len(set(ids))
