"""Arm runner and comparison on a small synthetic world (ADR 0016, spec 09, ticket 9.6)."""

from collections.abc import Iterator
from itertools import product

import pytest
from eval.arms import ARMS
from eval.run_arms import EvalResult, format_report, run_eval

SEEDS = (1,)
PHOTOS = 120
PER_CATEGORY = 15


@pytest.fixture(scope="module")
def result() -> Iterator[EvalResult]:
    yield run_eval(seeds=SEEDS, photos=PHOTOS, max_per_category=PER_CATEGORY)


def test_each_arm_scores_every_question(result: EvalResult) -> None:
    expected = set(product(ARMS, result.question_ids))

    assert result.question_ids
    assert set(result.scores) == expected


def test_comparison_reports_interval_for_a5_over_a1(result: EvalResult) -> None:
    verdict = result.verdicts["H3"]

    assert verdict.low is not None
    assert verdict.high is not None
    assert verdict.low <= verdict.high


def test_abstention_counts_as_correct_when_gold_is_none(result: EvalResult) -> None:
    abstention_ids = [q for q in result.question_ids if q.startswith("abstention-")]

    assert abstention_ids
    for qid in abstention_ids:
        expected = 1.0 if result.abstained[("A5", qid)] else 0.0
        assert result.scores[("A5", qid)] == expected


def test_report_has_no_photo_id_or_path(result: EvalResult) -> None:
    report = format_report(result)

    assert "C:" not in report
    assert "D:" not in report


def test_run_is_repeatable_when_seed_fixed(result: EvalResult) -> None:
    again = run_eval(seeds=SEEDS, photos=PHOTOS, max_per_category=PER_CATEGORY)

    assert again.scores == result.scores
    assert again.verdicts == result.verdicts


def test_hypothesis_table_lists_h2_to_h6_when_h1_is_removed(result: EvalResult) -> None:
    report = format_report(result)

    for number in range(2, 7):
        assert f"| H{number} |" in report
    assert "| H1 |" not in report
