"""Reciprocal rank fusion (Cormack 2009). Pure: ranked lists in, one ranked list out."""

from collections.abc import Hashable, Sequence

RRF_K = 60  # Cormack 2009; the constant that damps the weight of top ranks


def rrf[T: Hashable](
    lists: Sequence[Sequence[T]], k: int = RRF_K, weights: Sequence[float] | None = None
) -> list[T]:
    """Merge ranked lists. Score of an item = sum of weight / (k + rank), rank from 1.

    Ties keep the order in which the items first appear. No list is required to hold
    every item: an item missing from a list adds nothing for that list.
    """
    if weights is None:
        weights = [1.0] * len(lists)
    if len(weights) != len(lists):
        raise ValueError("weights and lists must have the same length")
    scores: dict[T, float] = {}
    for items, weight in zip(lists, weights, strict=True):
        for rank, item in enumerate(items, start=1):
            scores[item] = scores.get(item, 0.0) + weight / (k + rank)
    return sorted(scores, key=lambda item: -scores[item])
