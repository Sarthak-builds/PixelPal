"""Document metrics: per-type detection scores and entity dedup accuracy (ADR 0016, spec 04).

Pure functions, no dependency. `truth[i]` and `predicted[i]` are labels of item `i`. A predicted
`None` means "no document found" and counts as the `other` class.
"""

from collections import defaultdict
from collections.abc import Hashable, Sequence
from dataclasses import dataclass

OTHER = "other"


@dataclass(frozen=True)
class ClassScore:
    precision: float
    recall: float
    f1: float
    support: int  # number of truth items of this class


def _ratio(num: int, den: int) -> float:
    return num / den if den else 0.0


def detection_scores(
    truth: Sequence[str], predicted: Sequence[str | None]
) -> dict[str, ClassScore]:
    """Precision, recall and F1 for each document type, plus `other` (always included)."""
    if len(truth) != len(predicted):
        raise ValueError("truth and predicted need the same length")
    if not truth:
        raise ValueError("no items to score")
    guesses = [OTHER if p is None else p for p in predicted]
    labels = sorted({*truth, *guesses, OTHER})
    scores: dict[str, ClassScore] = {}
    for label in labels:
        pairs = list(zip(truth, guesses, strict=True))
        hit = sum(t == label and g == label for t, g in pairs)
        precision = _ratio(hit, sum(g == label for _, g in pairs))
        recall = _ratio(hit, sum(t == label for t, _ in pairs))
        f1 = _ratio(2 * hit, sum(g == label for _, g in pairs) + sum(t == label for t, _ in pairs))
        scores[label] = ClassScore(precision, recall, f1, sum(t == label for t in truth))
    return scores


def macro_f1(scores: dict[str, ClassScore]) -> float:
    """Mean F1 over the classes that have truth items (a class with none would add a fake 0)."""
    present = [s.f1 for s in scores.values() if s.support > 0]
    if not present:
        raise ValueError("no class has truth items")
    return sum(present) / len(present)


def dedup_accuracy(truth: Sequence[Hashable], predicted: Sequence[Hashable]) -> float:
    """Share of true entities rebuilt exactly: all their cards in one predicted entity, and
    that predicted entity holds no card of another true entity.

    `truth[i]` is the number label of card `i`; `predicted[i]` is the entity id the system gave.
    """
    if len(truth) != len(predicted):
        raise ValueError("truth and predicted need the same length")
    if not truth:
        raise ValueError("no items to score")
    true_groups: dict[Hashable, set[int]] = defaultdict(set)
    pred_groups: dict[Hashable, set[int]] = defaultdict(set)
    for i, (t, p) in enumerate(zip(truth, predicted, strict=True)):
        true_groups[t].add(i)
        pred_groups[p].add(i)
    exact = sum(group in pred_groups.values() for group in true_groups.values())
    return exact / len(true_groups)
