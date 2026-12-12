from pathlib import Path

import numpy as np
import pytest
from s3_faces import (
    REPO_ROOT,
    ensure_outside_repo,
    extract_faces,
    load_labelled,
    load_models,
)
from s3_threshold import ThresholdResult, choose_threshold, sweep_thresholds

# All vectors below are tiny made-up 2-D "embeddings" with cosines worked out by hand.


def test_sweep_reports_no_errors_when_clusters_are_separated() -> None:
    vectors = np.array([[1.0, 0.0], [0.99, 0.1], [0.0, 1.0], [0.1, 0.99]])
    labels = ["a", "a", "b", "b"]

    (result,) = sweep_thresholds(vectors, labels, [0.5])

    assert result.false_merge_rate == 0.0
    assert result.split_rate == 0.0
    assert result.same_pairs == 2
    assert result.different_pairs == 4


def test_sweep_counts_false_merge_when_two_people_look_identical() -> None:
    vectors = np.array([[1.0, 0.0], [1.0, 0.0]])  # cosine 1.0, but two different people

    (result,) = sweep_thresholds(vectors, ["a", "b"], [0.9])

    assert result.false_merge_rate == 1.0
    assert result.different_pairs == 1


def test_sweep_counts_split_when_same_person_looks_different() -> None:
    vectors = np.array([[1.0, 0.0], [0.0, 1.0]])  # cosine 0.0, but the same person

    (result,) = sweep_thresholds(vectors, ["a", "a"], [0.5])

    assert result.split_rate == 1.0
    assert result.same_pairs == 1


def test_sweep_normalises_vectors_when_lengths_differ() -> None:
    # (1, 0) and (2, 2) are 45 degrees apart: cosine = 0.7071 whatever the length.
    vectors = np.array([[1.0, 0.0], [2.0, 2.0]])

    low, high = sweep_thresholds(vectors, ["a", "a"], [0.70, 0.72])

    assert low.split_rate == 0.0  # 0.7071 >= 0.70, so the pair matches
    assert high.split_rate == 1.0  # 0.7071 < 0.72, so the pair is split


def test_choose_threshold_returns_lowest_when_false_merge_limit_is_met() -> None:
    vectors = np.array([[1.0, 0.0], [0.8, 0.6], [0.0, 1.0]])  # a, b, c: all different people
    results = sweep_thresholds(vectors, ["a", "b", "c"], [0.1, 0.5, 0.9])
    # Pair cosines: a-b 0.8, b-c 0.6, a-c 0.0. At 0.1: 2 of 3 merge. At 0.5: 2 of 3. At 0.9: 0 of 3.

    assert choose_threshold(results, max_false_merge_rate=0.0) == 0.9
    assert choose_threshold(results, max_false_merge_rate=0.7) == 0.1
    assert choose_threshold([], max_false_merge_rate=0.0) is None


# --- OpenCV wiring and the "faces never enter the repo" guard ---



def test_guard_refuses_output_dir_when_inside_repo() -> None:
    with pytest.raises(ValueError, match="inside the repo"):
        ensure_outside_repo(REPO_ROOT / "spikes" / "faces")


def test_guard_allows_output_dir_when_outside_repo(tmp_path: Path) -> None:
    ensure_outside_repo(tmp_path / "s3")  # no error


def test_choose_threshold_skips_lucky_low_value_when_higher_values_fail() -> None:
    # The rate dips to 0 at 0.3, rises at 0.4, and is 0 again at 0.5. A lucky dip at
    # 0.3 must not win: a threshold counts only if every higher threshold is also safe.
    results = [
        ThresholdResult(0.3, 0.0, 0.1, 10, 10),
        ThresholdResult(0.4, 0.5, 0.1, 10, 10),
        ThresholdResult(0.5, 0.0, 0.2, 10, 10),
    ]

    assert choose_threshold(results, max_false_merge_rate=0.0) == 0.5


@pytest.mark.integration
def test_no_faces_found_when_image_is_blank() -> None:
    detector, recognizer = load_models()
    blank = np.full((480, 640, 3), 200, dtype=np.uint8)

    assert extract_faces(detector, recognizer, blank) == []


def test_labels_come_from_folder_names_when_crops_are_sorted(tmp_path: Path) -> None:
    # Fake crops and vectors only: no real faces are used anywhere in the tests.
    for folder, crop in [("unsorted", "face_000003.jpg"), ("p1", "face_000001.jpg"), ("p2", "face_000002.jpg")]:
        (tmp_path / "crops" / folder).mkdir(parents=True, exist_ok=True)
        (tmp_path / "crops" / folder / crop).write_bytes(b"")
    np.savez(
        tmp_path / "embeddings.npz",
        names=np.array(["face_000001.jpg", "face_000002.jpg", "face_000003.jpg"]),
        vectors=np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]),
    )

    vectors, labels = load_labelled(tmp_path)

    assert labels == ["p1", "p2"]  # "unsorted" crops are not labelled, so they are ignored
    assert vectors.tolist() == [[1.0, 0.0], [0.0, 1.0]]
