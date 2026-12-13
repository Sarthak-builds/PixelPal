import math
from datetime import datetime, timedelta

from eval.generator.gallery import Gallery, GalleryPhoto, generate_gallery


def _camera(gallery: Gallery) -> list[GalleryPhoto]:
    return [p for p in gallery.photos if p.camera]


def _metres(a: GalleryPhoto, b: GalleryPhoto) -> float:
    assert a.lat is not None and a.lon is not None and b.lat is not None and b.lon is not None
    dy = (a.lat - b.lat) * 111_320
    dx = (a.lon - b.lon) * 111_320 * math.cos(math.radians(a.lat))
    return math.hypot(dx, dy)


def test_generator_is_deterministic_when_seed_fixed() -> None:
    a = generate_gallery(seed=7)
    b = generate_gallery(seed=7)
    c = generate_gallery(seed=8)

    assert a == b
    assert a != c


def test_boundaries_match_the_plan() -> None:
    gallery = generate_gallery(seed=1)
    camera = _camera(gallery)
    boundaries = set(gallery.boundaries)
    # (gap between two neighbouring camera photos, must it be a boundary?) — the hard cases
    plan = {
        timedelta(minutes=4, seconds=50): False,
        timedelta(minutes=5, seconds=10): True,
        timedelta(hours=1, minutes=30): None,  # twice: merged same place, and a no-GPS side
        timedelta(hours=5, minutes=55): True,
        timedelta(hours=6, minutes=5): True,
    }
    seen: set[timedelta] = set()
    for before, after in zip(camera, camera[1:], strict=False):
        gap = after.taken_at_utc - before.taken_at_utc
        if gap in plan and plan[gap] is not None:
            assert (after.taken_at_utc in boundaries) is plan[gap]
            seen.add(gap)

    assert len(gallery.boundaries) == 6
    assert list(gallery.boundaries) == sorted(gallery.boundaries)
    assert seen == {g for g, must in plan.items() if must is not None}
    camera_times = {p.taken_at_utc for p in camera}
    assert boundaries <= camera_times
    assert any(gap == timedelta(hours=1, minutes=30) for gap in _gaps(camera, boundaries, False))
    assert any(gap == timedelta(hours=1, minutes=30) for gap in _gaps(camera, boundaries, True))


def _gaps(
    camera: list[GalleryPhoto], boundaries: set[datetime], at_boundary: bool
) -> list[timedelta]:
    return [
        after.taken_at_utc - before.taken_at_utc
        for before, after in zip(camera, camera[1:], strict=False)
        if (after.taken_at_utc in boundaries) is at_boundary
    ]


def test_hard_cases_are_present() -> None:
    gallery = generate_gallery(seed=1)
    camera = _camera(gallery)
    others = [p for p in gallery.photos if not p.camera]
    jumps = [
        (a, b)
        for a, b in zip(camera, camera[1:], strict=False)
        if a.lat is not None and b.lat is not None and _metres(a, b) > 1_500
    ]

    assert any(p.time_source == "filename" for p in others)
    assert len(others) >= 3 and all(p.lat is None for p in others)
    assert any(p.lat is None for p in camera)
    assert len(jumps) == 1 and jumps[0][1].taken_at_utc in gallery.boundaries
    assert len({p.content_id for p in gallery.photos}) == len(gallery.photos)


def test_poi_truth_is_known() -> None:
    gallery = generate_gallery(seed=1)
    geotagged = {p.content_id for p in gallery.photos if p.lat is not None}

    assert set(gallery.poi_truth) == geotagged
    assert len(set(gallery.poi_truth.values())) == 4
    assert all(p.content_id not in gallery.poi_truth for p in gallery.photos if p.lat is None)
