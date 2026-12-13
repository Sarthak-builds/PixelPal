import pytest
from eval.metrics.bootstrap import bootstrap_diff, interval_above_zero
from eval.metrics.retrieval import jaccard, mrr, ndcg_at_k, recall_at_k


def test_recall_at_k_when_hits_in_top_k() -> None:
    ranked = ["a", "b", "c", "d"]

    assert recall_at_k(ranked, {"a", "c", "x"}, k=3) == pytest.approx(2 / 3)


def test_mrr_when_first_hit_is_third() -> None:
    ranked = ["x", "y", "a"]

    assert mrr([ranked], [{"a"}]) == pytest.approx(1 / 3)


def test_ndcg_is_one_when_ranking_is_ideal() -> None:
    ranked = ["a", "b"]

    assert ndcg_at_k(ranked, {"a", "b"}, k=2) == pytest.approx(1.0)


def test_jaccard_when_sets_overlap() -> None:
    assert jaccard({"a", "b", "c"}, {"b", "c", "d"}) == pytest.approx(2 / 4)


def test_jaccard_is_one_when_both_empty() -> None:
    assert jaccard(set(), set()) == 1.0


def test_bootstrap_interval_is_repeatable_when_seed_fixed() -> None:
    a = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0, 1.0]
    b = [0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0]

    first = bootstrap_diff(a, b, seed=7, resamples=500)
    second = bootstrap_diff(a, b, seed=7, resamples=500)

    assert first == second


def test_bootstrap_interval_contains_zero_when_arms_equal() -> None:
    a = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0, 1.0]

    result = bootstrap_diff(a, list(a), seed=3, resamples=500)

    assert result.low <= 0.0 <= result.high
    assert interval_above_zero(result) is False


def test_bootstrap_interval_above_zero_when_a_clearly_better() -> None:
    a = [1.0] * 40 + [0.0] * 10
    b = [0.0] * 50

    result = bootstrap_diff(a, b, seed=5, resamples=2000)

    assert interval_above_zero(result) is True


def test_bootstrap_raises_when_lengths_differ() -> None:
    with pytest.raises(ValueError):
        bootstrap_diff([1.0, 0.0], [1.0], seed=1)
