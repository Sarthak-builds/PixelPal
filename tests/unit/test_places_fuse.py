import math

from pixelpal.memory.places_fuse import (
    PlaceScoringConfig,
    ScoredInput,
    choose_place,
    score_candidate,
    should_create_place_row,
)


def test_score_decays_with_distance_when_candidate_is_farther() -> None:
    assert score_candidate(0.0, 40.0) == 1.0
    assert math.isclose(score_candidate(40.0, 40.0), math.exp(-1))
    assert score_candidate(10.0, 40.0) > score_candidate(80.0, 40.0)


def _poi(poi_id: int, distance_m: float, locality: str | None = "Pune") -> ScoredInput:
    return ScoredInput(
        poi_id=poi_id,
        name=f"poi-{poi_id}",
        category="cafe",
        distance_m=distance_m,
        locality=locality,
    )


def test_top_poi_wins_when_score_and_lead_pass() -> None:
    choice = choose_place([_poi(1, 5.0), _poi(2, 60.0)], PlaceScoringConfig())

    assert choice is not None
    assert choice.poi_id == 1
    assert math.isclose(choice.score, score_candidate(5.0, 40.0))


def test_locality_only_when_lead_too_small() -> None:
    choice = choose_place([_poi(1, 10.0), _poi(2, 12.0)], PlaceScoringConfig())

    assert choice is not None
    assert choice.poi_id is None
    assert choice.locality == "Pune"


def test_no_place_when_no_candidates() -> None:
    assert choose_place([], PlaceScoringConfig()) is None


def test_no_place_when_weak_and_no_locality() -> None:
    far = [_poi(1, 90.0, locality=None), _poi(2, 95.0, locality=None)]

    assert choose_place(far, PlaceScoringConfig()) is None


def test_locality_only_when_top_score_below_minimum() -> None:
    choice = choose_place([_poi(1, 90.0)], PlaceScoringConfig())

    assert choice is not None
    assert choice.poi_id is None
    assert choice.locality == "Pune"


def test_locality_only_when_scores_equal() -> None:
    choice = choose_place([_poi(1, 10.0), _poi(2, 10.0)], PlaceScoringConfig())

    assert choice is not None
    assert choice.poi_id is None


def test_single_candidate_wins_when_score_passes() -> None:
    choice = choose_place([_poi(7, 10.0)], PlaceScoringConfig())

    assert choice is not None
    assert choice.poi_id == 7


def test_poi_wins_when_score_exactly_at_threshold() -> None:
    config = PlaceScoringConfig(min_score=score_candidate(20.0, 40.0))

    choice = choose_place([_poi(1, 20.0)], config)

    assert choice is not None
    assert choice.poi_id == 1


def test_poi_wins_when_lead_exactly_at_threshold() -> None:
    top, second = score_candidate(10.0, 40.0), score_candidate(30.0, 40.0)
    config = PlaceScoringConfig(min_lead=top - second)

    choice = choose_place([_poi(1, 10.0), _poi(2, 30.0)], config)

    assert choice is not None
    assert choice.poi_id == 1


def test_only_top_k_candidates_are_scored_when_top_k_is_one() -> None:
    config = PlaceScoringConfig(top_k=1)
    # Without the cut the runner-up (distance 12) blocks the lead; with top_k=1 it is ignored.
    choice = choose_place([_poi(1, 10.0), _poi(2, 12.0)], config)

    assert choice is not None
    assert choice.poi_id == 1


def test_place_row_created_only_after_two_episodes_when_not_user_named() -> None:
    assert not should_create_place_row(episode_count=1, user_named=False)
    assert should_create_place_row(episode_count=2, user_named=False)


def test_place_row_created_when_user_named() -> None:
    assert should_create_place_row(episode_count=0, user_named=True)
