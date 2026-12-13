from datetime import UTC, datetime, timedelta
from typing import Any

from eval.generator.gallery import generate_gallery
from eval.metrics.episodes import boundary_f1

from pixelpal.memory.episodes import (
    EpisodeDraft,
    SegmenterConfig,
    SegmentPhoto,
    segment,
    stable_ids,
)
from pixelpal.perception.exif_time import TimeSource

T0 = datetime(2025, 5, 1, 9, 0, tzinfo=UTC)
CONFIG = SegmenterConfig()
_NEAR = (10.0, 70.0)
_NORTH_2KM = (10.0 + 2000 / 111_320, 70.0)  # fake point, 2 km from _NEAR
_NORTH_100M = (10.0 + 100 / 111_320, 70.0)


def _photo(
    index: int,
    offset: timedelta,
    *,
    point: tuple[float, float] | None = None,
    camera: bool = True,
    time_source: TimeSource = "exif_offset",
    place_key: str | None = None,
    locality_key: str | None = None,
) -> SegmentPhoto:
    return SegmentPhoto(
        content_hash=f"h{index:04d}",
        taken_at_utc=T0 + offset,
        lat=point[0] if point else None,
        lon=point[1] if point else None,
        camera=camera,
        time_source=time_source,
        place_key=place_key,
        locality_key=locality_key,
    )


def _burst(
    start: int, first: timedelta, count: int, step: timedelta, **kw: Any
) -> list[SegmentPhoto]:
    return [_photo(start + i, first + step * i, **kw) for i in range(count)]


def _sizes(drafts: list[EpisodeDraft]) -> list[int]:
    return [len(d.photo_hashes) for d in drafts]


def test_screenshot_excluded_from_episodes_when_photo_is_a_screenshot() -> None:
    photos = _burst(0, timedelta(0), 3, timedelta(minutes=1))
    photos.append(_photo(10, timedelta(seconds=30), camera=False))
    photos.append(_photo(11, timedelta(seconds=90), time_source="filename"))

    drafts = segment(photos, CONFIG)

    assert _sizes(drafts) == [3]
    assert "h0010" not in drafts[0].photo_hashes
    assert "h0011" not in drafts[0].photo_hashes


def test_gap_rule_splits_when_gap_far_above_local_mean() -> None:
    a = _burst(0, timedelta(0), 5, timedelta(minutes=1))
    b = _burst(5, timedelta(minutes=24), 5, timedelta(minutes=1))  # 20 min gap, 20x the mean

    drafts = segment(a + b, CONFIG)

    assert _sizes(drafts) == [5, 5]
    assert drafts[1].start == T0 + timedelta(minutes=24)


def test_never_split_when_gap_is_under_five_minutes() -> None:
    a = _burst(0, timedelta(0), 8, timedelta(seconds=5))
    b = _burst(8, timedelta(seconds=35 + 240), 8, timedelta(seconds=5))  # 4 min gap, 48x mean

    assert _sizes(segment(a + b, CONFIG)) == [16]


def test_always_split_when_gap_is_over_six_hours() -> None:
    photos = _burst(0, timedelta(0), 4, timedelta(hours=7))  # every gap equals the mean

    assert _sizes(segment(photos, CONFIG)) == [1, 1, 1, 1]


def test_split_when_gps_jump_over_1_5_km() -> None:
    a = _burst(0, timedelta(0), 4, timedelta(minutes=1), point=_NEAR)
    b = _burst(4, timedelta(minutes=8), 4, timedelta(minutes=1), point=_NORTH_2KM)

    assert _sizes(segment(a + b, CONFIG)) == [4, 4]


def test_adjacent_segments_merged_when_same_place_and_gap_under_two_hours() -> None:
    a = _burst(0, timedelta(0), 4, timedelta(minutes=1), point=_NEAR)
    b = _burst(4, timedelta(minutes=93), 4, timedelta(minutes=1), point=_NORTH_100M)

    assert _sizes(segment(a + b, CONFIG)) == [8]


def test_merge_when_place_key_matches_without_gps() -> None:
    a = _burst(0, timedelta(0), 4, timedelta(minutes=1), place_key="poi_cafe")
    b = _burst(4, timedelta(minutes=93), 4, timedelta(minutes=1), place_key="poi_cafe")

    assert _sizes(segment(a + b, CONFIG)) == [8]


def test_no_merge_when_gps_jump_split_and_only_locality_shared_when_under_two_hours() -> None:
    a = _burst(0, timedelta(0), 4, timedelta(minutes=1), point=_NEAR, locality_key="loc")
    b = _burst(
        4, timedelta(minutes=4), 4, timedelta(minutes=1), point=_NORTH_2KM, locality_key="loc"
    )

    assert _sizes(segment(a + b, CONFIG)) == [4, 4]


def test_merge_when_gps_jump_split_and_place_key_shared_when_under_two_hours() -> None:
    a = _burst(0, timedelta(0), 4, timedelta(minutes=1), point=_NEAR, place_key="poi")
    b = _burst(4, timedelta(minutes=4), 4, timedelta(minutes=1), point=_NORTH_2KM, place_key="poi")

    assert _sizes(segment(a + b, CONFIG)) == [8]


def test_no_merge_when_one_side_has_no_gps() -> None:
    a = _burst(0, timedelta(0), 4, timedelta(minutes=1), point=_NEAR)
    b = _burst(4, timedelta(minutes=93), 4, timedelta(minutes=1))

    assert _sizes(segment(a + b, CONFIG)) == [4, 4]


def test_no_merge_when_gap_is_two_hours_or_more() -> None:
    a = _burst(0, timedelta(0), 4, timedelta(minutes=1), point=_NEAR)
    b = _burst(4, timedelta(hours=2, minutes=4), 4, timedelta(minutes=1), point=_NEAR)

    assert _sizes(segment(a + b, CONFIG)) == [4, 4]


def test_identical_timestamps_stay_in_one_episode_when_gap_floor_applies() -> None:
    photos = [_photo(i, timedelta(0)) for i in range(5)]

    assert _sizes(segment(photos, CONFIG)) == [5]


def test_episode_id_kept_when_jaccard_at_least_half() -> None:
    old = {7: frozenset({"a", "b", "c", "d"}), 8: frozenset({"x", "y"})}
    new = [
        EpisodeDraft(photo_hashes=("a", "b", "c", "e"), start=T0, end=T0),  # J = 3/5
        EpisodeDraft(photo_hashes=("x", "q", "r", "s"), start=T0, end=T0),  # J = 1/5
    ]

    assert stable_ids(old, new) == [7, None]


def test_episode_id_used_once_when_two_new_episodes_overlap_one_old() -> None:
    old = {7: frozenset({"a", "b", "c", "d"})}
    new = [
        EpisodeDraft(photo_hashes=("a", "b"), start=T0, end=T0),  # J = 1/2
        EpisodeDraft(photo_hashes=("a", "b", "c"), start=T0, end=T0),  # J = 3/4
    ]

    assert stable_ids(old, new) == [None, 7]


def test_boundary_f1_at_least_target_when_run_on_synthetic_gallery() -> None:
    for seed in (1, 2, 3):
        gallery = generate_gallery(seed)
        photos = [
            SegmentPhoto(
                content_hash=p.content_id,
                taken_at_utc=p.taken_at_utc,
                lat=p.lat,
                lon=p.lon,
                camera=p.camera,
                time_source=p.time_source,
            )
            for p in gallery.photos
        ]

        drafts = segment(photos, CONFIG)

        predicted = [d.start for d in drafts[1:]]
        assert boundary_f1(gallery.boundaries, predicted).f1 >= 0.85
