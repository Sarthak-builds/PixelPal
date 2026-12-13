import pytest
from eval.metrics.facts import fact_score


def test_precision_is_share_of_derived_facts_that_are_true() -> None:
    score = fact_score({"a", "b", "c", "d"}, {"a", "b", "c", "x"})

    assert (score.derived, score.correct) == (4, 3)
    assert score.precision == pytest.approx(0.75)
    assert score.junk_rate == pytest.approx(0.25)
    assert score.recall == pytest.approx(0.75)


def test_precision_is_none_when_no_fact_was_derived() -> None:
    score = fact_score(set(), {"a"})

    assert score.precision is None and score.junk_rate is None
    assert score.recall == 0.0


def test_recall_is_none_when_nothing_is_true() -> None:
    assert fact_score({"a"}, set()).recall is None


def test_precision_recorded_on_synthetic_gallery_when_fact_step_runs() -> None:
    from eval.facts_eval import score_seed

    result = score_seed(1)

    assert result.facts > 0
    assert result.visits.precision is not None and result.visits.junk_rate is not None
    assert result.visits.junk_rate < 0.02  # ADR 0016 target
    assert result.uncovered == 0  # every derived fact reaches a photo
