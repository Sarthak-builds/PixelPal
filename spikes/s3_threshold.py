"""Spike S3: sweep a cosine threshold over labelled face embeddings. Pure functions.

Throwaway; never imported by src/. It sees only vectors and labels, never photos or names.
"""
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ThresholdResult:
    threshold: float
    false_merge_rate: float  # different-person pairs at or above the threshold
    split_rate: float  # same-person pairs below the threshold
    different_pairs: int
    same_pairs: int


def sweep_thresholds(
    embeddings: np.ndarray, labels: Sequence[str], thresholds: Sequence[float]
) -> list[ThresholdResult]:
    unit = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
    cosine = unit @ unit.T
    i, j = np.triu_indices(len(labels), k=1)  # each pair once
    names = np.asarray(labels)
    same = names[i] == names[j]
    scores = cosine[i, j]
    results = []
    for t in thresholds:
        matched = scores >= t
        diff_n, same_n = int((~same).sum()), int(same.sum())
        merges = int((matched & ~same).sum())
        splits = int((~matched & same).sum())
        results.append(ThresholdResult(
            threshold=t,
            false_merge_rate=merges / diff_n if diff_n else 0.0,
            split_rate=splits / same_n if same_n else 0.0,
            different_pairs=diff_n,
            same_pairs=same_n,
        ))
    return results


def choose_threshold(
    results: Sequence[ThresholdResult], max_false_merge_rate: float
) -> float | None:
    """Lowest threshold that is safe, where "safe" means its false-merge rate AND the rate
    of every higher threshold are within the limit. This stops a lucky dip on small data
    from winning. Fewest splits among the safe thresholds."""
    safe = None
    for result in sorted(results, key=lambda r: r.threshold, reverse=True):
        if result.false_merge_rate > max_false_merge_rate:
            break
        safe = result.threshold
    return safe
