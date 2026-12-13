from datetime import UTC, datetime, timedelta

import pytest
from eval.metrics.episodes import boundary_f1, place_top1

T0 = datetime(2025, 3, 1, 9, 0, tzinfo=UTC)
TRUTH = [T0, T0 + timedelta(hours=3), T0 + timedelta(hours=9)]


def test_boundary_f1_is_one_when_boundaries_are_true() -> None:
    assert boundary_f1(TRUTH, list(TRUTH)).f1 == 1.0


def test_boundary_f1_drops_when_one_boundary_shifts_over_tolerance() -> None:
    shifted = [TRUTH[0], TRUTH[1] + timedelta(minutes=16), TRUTH[2]]
    near = [TRUTH[0], TRUTH[1] + timedelta(minutes=15), TRUTH[2]]

    score = boundary_f1(TRUTH, shifted)

    assert score.precision == pytest.approx(2 / 3)
    assert score.recall == pytest.approx(2 / 3)
    assert boundary_f1(TRUTH, near).f1 == 1.0


def test_boundary_f1_matches_each_boundary_once() -> None:
    doubled = [TRUTH[0], TRUTH[0] + timedelta(minutes=1), TRUTH[1], TRUTH[2]]

    assert boundary_f1(TRUTH, doubled).precision == pytest.approx(3 / 4)


def test_boundary_f1_handles_empty_lists() -> None:
    assert boundary_f1([], []).f1 == 1.0
    assert boundary_f1(TRUTH, []).f1 == 0.0


def test_place_top1_counts_missing_and_wrong_as_misses() -> None:
    truth = {"a": "p1", "b": "p2", "c": "p3", "d": "p4"}

    assert place_top1(truth, {"a": "p1", "b": "p9", "c": None}) == 0.25
    assert place_top1(truth, dict(truth)) == 1.0
