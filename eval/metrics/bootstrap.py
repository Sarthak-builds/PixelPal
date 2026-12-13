"""Paired bootstrap for the difference between two arms (ADR 0016, spec 09).

The resampled unit is the question index: the same questions are drawn for both arms, so the
pairing of the two score lists is kept. Percentile interval, numpy only.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class BootstrapResult:
    mean_diff: float
    low: float
    high: float
    resamples: int
    seed: int


def bootstrap_diff(
    a: Sequence[float],
    b: Sequence[float],
    *,
    seed: int,
    resamples: int = 10_000,
    confidence: float = 0.95,
) -> BootstrapResult:
    """Percentile interval of mean(a - b) over paired question resamples.

    The seed fixes the draws, so the same input gives the same interval on every run.
    """
    if len(a) != len(b):
        raise ValueError("a and b need the same length")
    if not a:
        raise ValueError("no questions to compare")
    diffs = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(diffs), size=(resamples, len(diffs)))
    resampled_means = diffs[picks].mean(axis=1)
    tail = (1 - confidence) / 2
    low, high = np.quantile(resampled_means, [tail, 1 - tail])
    return BootstrapResult(
        mean_diff=float(diffs.mean()),
        low=float(low),
        high=float(high),
        resamples=resamples,
        seed=seed,
    )


def interval_above_zero(result: BootstrapResult) -> bool:
    """True when the whole interval is above zero, so arm a is better at this confidence."""
    return result.low > 0.0
