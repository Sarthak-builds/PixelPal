"""Episode metrics: Boundary F1 and place top-1 (ADR 0016, ADR 0018).

Boundary F1 counts a predicted boundary as right when it lies within a tolerance (default
±15 min) of a true boundary. Each true boundary matches at most one predicted boundary.
Pure functions, no dependency.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

DEFAULT_TOLERANCE = timedelta(minutes=15)


@dataclass(frozen=True)
class BoundaryScore:
    precision: float
    recall: float
    f1: float


def _matches(truth: list[datetime], predicted: list[datetime], tolerance: timedelta) -> int:
    """One-to-one matches. A greedy sweep over two sorted lists is optimal on a line."""
    i = j = matched = 0
    while i < len(truth) and j < len(predicted):
        if abs(truth[i] - predicted[j]) <= tolerance:
            matched += 1
            i += 1
            j += 1
        elif truth[i] < predicted[j]:
            i += 1
        else:
            j += 1
    return matched


def boundary_f1(
    truth: Sequence[datetime],
    predicted: Sequence[datetime],
    tolerance: timedelta = DEFAULT_TOLERANCE,
) -> BoundaryScore:
    if not truth and not predicted:
        return BoundaryScore(1.0, 1.0, 1.0)  # nothing to find, nothing invented
    matched = _matches(sorted(truth), sorted(predicted), tolerance)
    precision = matched / len(predicted) if predicted else 0.0
    recall = matched / len(truth) if truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if matched else 0.0
    return BoundaryScore(precision, recall, f1)


def place_top1(truth: Mapping[str, str], predicted: Mapping[str, str | None]) -> float:
    """Share of true-POI photos whose predicted POI is right. Missing or None is a miss."""
    if not truth:
        raise ValueError("no photos to score")
    hits = sum(predicted.get(photo) == poi for photo, poi in truth.items())
    return hits / len(truth)
