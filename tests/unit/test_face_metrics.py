import pytest
from eval.metrics.faces import bcubed, merge_rate, split_rate


def test_bcubed_f1_is_one_for_perfect_clustering() -> None:
    truth = ["a", "a", "b", "b", "c"]
    predicted = ["x", "x", "y", "y", "z"]  # labels differ; only the grouping counts

    score = bcubed(truth, predicted)

    assert (score.precision, score.recall, score.f1) == (1.0, 1.0, 1.0)


def test_bcubed_recall_is_low_when_all_faces_share_one_cluster() -> None:
    truth = ["a", "a", "b", "b"]

    score = bcubed(truth, ["x"] * 4)

    assert score.recall == 1.0
    assert score.precision == pytest.approx(0.5)
    assert score.f1 == pytest.approx(2 / 3)


def test_bcubed_precision_is_one_when_every_face_is_a_singleton() -> None:
    truth = ["a", "a", "b", "b"]

    score = bcubed(truth, ["1", "2", "3", "4"])

    assert score.precision == 1.0
    assert score.recall == pytest.approx(0.5)


def test_bcubed_matches_hand_computed_example() -> None:
    # truth:     a a a b b   predicted: x x y y y
    # precision per item: 1, 1, 1/3 (a in y), 2/3, 2/3 (b in y: 2 of 3) -> (2 + 1/3 + 4/3) / 5
    # recall per item: a in x: 2/3 (x holds 2 of 3 a), b in y: 2/2 = 1, a in y: 1/3
    truth = ["a", "a", "a", "b", "b"]
    predicted = ["x", "x", "y", "y", "y"]

    score = bcubed(truth, predicted)

    assert score.precision == pytest.approx((1 + 1 + 1 / 3 + 2 / 3 + 2 / 3) / 5)
    assert score.recall == pytest.approx((2 / 3 + 2 / 3 + 1 / 3 + 1 + 1) / 5)


def test_bcubed_rejects_different_lengths() -> None:
    with pytest.raises(ValueError):
        bcubed(["a"], ["x", "y"])


def test_merge_rate_counts_persons_that_hold_two_identities() -> None:
    truth = ["a", "a", "b", "c", "d"]
    predicted = ["x", "x", "y", "y", "z"]  # y holds b and c

    assert merge_rate(truth, predicted) == pytest.approx(1 / 3)


def test_split_rate_counts_identities_spread_over_two_persons() -> None:
    truth = ["a", "a", "b", "c", "d"]
    predicted = ["x", "y", "z", "z", "w"]  # a is split over x and y

    assert split_rate(truth, predicted) == pytest.approx(1 / 4)
