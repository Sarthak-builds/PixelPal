import pytest
from eval.metrics.documents import dedup_accuracy, detection_scores, macro_f1


def test_per_type_f1_is_one_for_perfect_detection() -> None:
    truth = ["aadhaar", "pan", "passport", "other"]

    scores = detection_scores(truth, list(truth))

    assert {label: s.f1 for label, s in scores.items()} == {
        "aadhaar": 1.0,
        "pan": 1.0,
        "passport": 1.0,
        "other": 1.0,
    }
    assert macro_f1(scores) == 1.0


def test_scores_match_hand_computation_when_detection_has_errors() -> None:
    truth = ["aadhaar", "aadhaar", "pan", "other"]
    predicted = ["aadhaar", "pan", "pan", None]

    scores = detection_scores(truth, predicted)

    assert (scores["aadhaar"].precision, scores["aadhaar"].recall) == (1.0, 0.5)
    assert scores["aadhaar"].f1 == pytest.approx(2 / 3)
    assert (scores["pan"].precision, scores["pan"].recall) == (0.5, 1.0)
    assert scores["pan"].f1 == pytest.approx(2 / 3)
    assert scores["other"].f1 == 1.0  # None counts as `other`
    assert macro_f1(scores) == pytest.approx((2 / 3 + 2 / 3 + 1.0) / 3)


def test_class_scores_zero_when_never_predicted() -> None:
    scores = detection_scores(["pan", "pan"], ["aadhaar", "aadhaar"])

    assert scores["pan"].f1 == 0.0
    assert scores["aadhaar"].precision == 0.0  # predicted twice, truth never aadhaar
    assert scores["aadhaar"].support == 0


def test_macro_f1_ignores_classes_without_truth_when_scoring() -> None:
    scores = detection_scores(["pan", "pan"], ["pan", "aadhaar"])

    assert macro_f1(scores) == pytest.approx(scores["pan"].f1)


def test_scoring_refuses_empty_or_unequal_input() -> None:
    with pytest.raises(ValueError):
        detection_scores([], [])
    with pytest.raises(ValueError):
        detection_scores(["pan"], [])
    with pytest.raises(ValueError):
        dedup_accuracy(["n1"], ["e1", "e2"])


def test_dedup_is_one_when_cards_of_a_number_share_one_entity() -> None:
    truth = ["n1", "n1", "n2", "n3"]

    assert dedup_accuracy(truth, ["e1", "e1", "e2", "e3"]) == 1.0
    assert dedup_accuracy(truth, ["a", "a", "b", "c"]) == 1.0  # ids differ, groups match


def test_dedup_counts_split_and_merged_entities_as_wrong() -> None:
    truth = ["n1", "n1", "n2", "n3"]

    split = ["e1", "e2", "e3", "e4"]  # n1 split in two
    merged = ["e1", "e1", "e1", "e2"]  # n2 swallowed into n1's entity

    assert dedup_accuracy(truth, split) == pytest.approx(2 / 3)
    assert dedup_accuracy(truth, merged) == pytest.approx(1 / 3)
