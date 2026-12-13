"""Clustering metrics for faces: BCubed and person-level merge and split rates (ADR 0016).

BCubed follows Amigo et al., arXiv 1706.05067: precision and recall are averaged per item.
Pure functions, no dependency. `truth[i]` and `predicted[i]` are labels of item `i`.
"""

from collections import Counter, defaultdict
from collections.abc import Hashable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class BCubed:
    precision: float
    recall: float
    f1: float


def _check(truth: Sequence[Hashable], predicted: Sequence[Hashable]) -> None:
    if len(truth) != len(predicted):
        raise ValueError("truth and predicted need the same length")


def bcubed(truth: Sequence[Hashable], predicted: Sequence[Hashable]) -> BCubed:
    _check(truth, predicted)
    if not truth:
        raise ValueError("no items to score")
    pair_counts = Counter(zip(truth, predicted, strict=True))
    truth_sizes, predicted_sizes = Counter(truth), Counter(predicted)
    precision = recall = 0.0
    for (true_label, pred_label), shared in pair_counts.items():
        # each of the `shared` items has `shared` same-class mates in its own cluster
        precision += shared * (shared / predicted_sizes[pred_label])
        recall += shared * (shared / truth_sizes[true_label])
    precision, recall = precision / len(truth), recall / len(truth)
    f1 = 2 * precision * recall / (precision + recall)
    return BCubed(precision, recall, f1)


def _spread_rate(keys: Sequence[Hashable], values: Sequence[Hashable]) -> float:
    """Share of distinct `keys` that appear with two or more distinct `values`."""
    _check(keys, values)
    if not keys:
        raise ValueError("no items to score")
    seen: dict[Hashable, set[Hashable]] = defaultdict(set)
    for key, value in zip(keys, values, strict=True):
        seen[key].add(value)
    return sum(len(v) >= 2 for v in seen.values()) / len(seen)


def merge_rate(truth: Sequence[Hashable], predicted: Sequence[Hashable]) -> float:
    """Share of predicted persons that hold faces of two or more true identities."""
    return _spread_rate(predicted, truth)


def split_rate(truth: Sequence[Hashable], predicted: Sequence[Hashable]) -> float:
    """Share of true identities whose faces sit in two or more predicted persons."""
    return _spread_rate(truth, predicted)
