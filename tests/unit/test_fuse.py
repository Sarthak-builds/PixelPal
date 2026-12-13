import pytest

from pixelpal.query.fuse import rrf


def test_rrf_ranks_item_in_both_lists_first() -> None:
    # "b" is only second in each list, but it is the only item both lists agree on.
    assert rrf([["a", "b"], ["c", "b"]])[0] == "b"


def test_rrf_uses_weights_when_given() -> None:
    assert rrf([["a"], ["b"]], weights=[1.0, 3.0]) == ["b", "a"]


def test_rrf_rejects_weights_when_count_differs_from_lists() -> None:
    with pytest.raises(ValueError):
        rrf([["a"], ["b"]], weights=[1.0])
