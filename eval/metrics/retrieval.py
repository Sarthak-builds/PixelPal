"""Ranking metrics for retrieval: recall@k, MRR, nDCG@k and Jaccard (ADR 0016, spec 09).

Pure functions, no dependency. Gains are binary: an item is relevant or not.
"""

import math
from collections.abc import Collection, Sequence


def recall_at_k(ranked: Sequence[str], relevant: Collection[str], k: int) -> float:
    """Share of relevant items found in the top k.

    Returns 0.0 when `relevant` is empty. Nothing can be found, so the score is 0.0, not 1.0.
    A query with no relevant item should be left out of the mean by the caller.
    """
    if not relevant:
        return 0.0
    found = set(ranked[:k]) & set(relevant)
    return len(found) / len(set(relevant))


def reciprocal_rank(ranked: Sequence[str], relevant: Collection[str]) -> float:
    """1 / rank of the first relevant item (rank starts at 1); 0.0 when none is found."""
    for position, item in enumerate(ranked):
        if item in relevant:
            return 1 / (position + 1)
    return 0.0


def mrr(rankings: Sequence[Sequence[str]], relevants: Sequence[Collection[str]]) -> float:
    """Mean reciprocal rank over questions. `rankings[i]` goes with `relevants[i]`."""
    if len(rankings) != len(relevants):
        raise ValueError("rankings and relevants need the same length")
    if not rankings:
        raise ValueError("no questions to score")
    return sum(reciprocal_rank(r, rel) for r, rel in zip(rankings, relevants, strict=True)) / len(
        rankings
    )


def ndcg_at_k(ranked: Sequence[str], relevant: Collection[str], k: int) -> float:
    """Binary-gain nDCG@k with a log2 discount.

    A relevant item counts once: a repeat later in the ranking adds no gain. Returns 0.0 when
    `relevant` is empty, the same choice as `recall_at_k`.
    """
    ideal_hits = min(len(set(relevant)), k)
    if ideal_hits == 0:
        return 0.0
    seen: set[str] = set()
    dcg = 0.0
    for position, item in enumerate(ranked[:k]):
        if item in relevant and item not in seen:
            seen.add(item)
            dcg += 1 / math.log2(position + 2)
    ideal = sum(1 / math.log2(position + 2) for position in range(ideal_hits))
    return dcg / ideal


def jaccard(a: Collection[str], b: Collection[str]) -> float:
    """|a and b| / |a or b|. Two empty sets are the same set, so the score is 1.0."""
    set_a, set_b = set(a), set(b)
    union = set_a | set_b
    if not union:
        return 1.0
    return len(set_a & set_b) / len(union)
