"""Episode segmenter, steps 1 to 4 (ADR 0011, architecture.md section 7.2).

Pure: photos in, drafts out. No DB, no logging of points. Only camera photos form episodes.
All numbers are start values in `SegmenterConfig`.
"""

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict

from pixelpal.config import Settings
from pixelpal.perception.exif_time import TimeSource
from pixelpal.perception.geo import GeoPoint, haversine_m

_CAMERA_SOURCES: frozenset[TimeSource] = frozenset({"exif_offset", "exif_gps", "exif_home_tz"})


class SegmentPhoto(BaseModel):
    model_config = ConfigDict(frozen=True)

    content_hash: str
    taken_at_utc: datetime
    lat: float | None = None
    lon: float | None = None
    camera: bool
    time_source: TimeSource
    place_key: str | None = None
    locality_key: str | None = None


class EpisodeDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    photo_hashes: tuple[str, ...]  # in time order
    start: datetime
    end: datetime


class SegmenterConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    gap_ratio: float = 17.0
    gap_window: int = 10
    min_split_gap: timedelta = timedelta(minutes=5)
    max_gap: timedelta = timedelta(hours=6)
    min_gap_seconds: float = 1.0
    gps_jump_m: float = 1500.0
    merge_max_gap: timedelta = timedelta(hours=2)
    merge_radius_m: float = 200.0

    @classmethod
    def from_settings(cls, settings: Settings) -> "SegmenterConfig":
        return cls(
            gap_ratio=settings.episode_gap_ratio,
            gap_window=settings.episode_gap_window,
            min_split_gap=timedelta(minutes=settings.episode_min_split_minutes),
            max_gap=timedelta(hours=settings.episode_max_gap_hours),
            gps_jump_m=settings.episode_gps_jump_m,
            merge_max_gap=timedelta(hours=settings.episode_merge_max_gap_hours),
            merge_radius_m=settings.episode_merge_radius_m,
        )


# A segment is a list of photos; the helpers below never mutate their inputs.
_Segment = list[SegmentPhoto]


def _haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    return haversine_m(GeoPoint(lat=a[0], lon=a[1]), GeoPoint(lat=b[0], lon=b[1]))


def _point(photo: SegmentPhoto) -> tuple[float, float] | None:
    return (photo.lat, photo.lon) if photo.lat is not None and photo.lon is not None else None


def _camera_sorted(photos: Sequence[SegmentPhoto]) -> _Segment:
    kept = [p for p in photos if p.camera and p.time_source in _CAMERA_SOURCES]
    return sorted(kept, key=lambda p: (p.taken_at_utc, p.content_hash))


def _gaps(photos: _Segment, floor: float) -> list[float]:
    """gaps[i] is the gap in seconds between photo i and photo i + 1, floored."""
    return [
        max(floor, (b.taken_at_utc - a.taken_at_utc).total_seconds())
        for a, b in zip(photos, photos[1:], strict=False)
    ]


def _gap_split_indexes(gaps: list[float], config: SegmenterConfig) -> set[int]:
    """Indexes i where a new segment starts at photo i + 1."""
    logs = [math.log(g) for g in gaps]
    threshold = math.log(config.gap_ratio)
    splits: set[int] = set()
    for i, gap in enumerate(gaps):
        if gap < config.min_split_gap.total_seconds():
            continue
        if gap > config.max_gap.total_seconds():
            splits.add(i)
            continue
        lo, hi = max(0, i - config.gap_window), min(len(gaps), i + config.gap_window + 1)
        around = [logs[j] for j in range(lo, hi) if j != i]
        if around and logs[i] >= threshold + sum(around) / len(around):
            splits.add(i)
    return splits


def _cut(photos: _Segment, splits: set[int]) -> list[_Segment]:
    segments: list[_Segment] = []
    current: _Segment = []
    for i, photo in enumerate(photos):
        current.append(photo)
        if i in splits:
            segments.append(current)
            current = []
    if current:
        segments.append(current)
    return segments


def _split_on_gps_jump(segment_: _Segment, jump_m: float) -> list[_Segment]:
    """Split where two consecutive geotagged photos are further apart than `jump_m`."""
    parts: list[_Segment] = [[]]
    last: tuple[float, float] | None = None
    for photo in segment_:
        here = _point(photo)
        if here is not None and last is not None and _haversine_m(last, here) > jump_m:
            parts.append([])
        parts[-1].append(photo)
        if here is not None:
            last = here
    return parts


def _centre(segment_: _Segment) -> tuple[float, float] | None:
    points = [p for p in map(_point, segment_) if p is not None]
    if not points:
        return None
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


def _same_place(a: _Segment, b: _Segment, radius_m: float, *, use_locality: bool = True) -> bool:
    # A locality is wider than the GPS-jump limit, so it must not undo a GPS-jump split.
    for key in ("place_key", "locality_key") if use_locality else ("place_key",):
        keys_a = {getattr(p, key) for p in a} - {None}
        keys_b = {getattr(p, key) for p in b} - {None}
        if keys_a & keys_b:
            return True
    ca, cb = _centre(a), _centre(b)
    return ca is not None and cb is not None and _haversine_m(ca, cb) <= radius_m


def _merge_adjacent(
    segments: list[_Segment], jump_before: list[bool], config: SegmenterConfig
) -> list[_Segment]:
    """Merge neighbours at one place. `jump_before[i]`: segment i was cut by a GPS jump."""
    merged: list[_Segment] = []
    for current, jumped in zip(segments, jump_before, strict=True):
        if merged:
            gap = current[0].taken_at_utc - merged[-1][-1].taken_at_utc
            if gap < config.merge_max_gap and _same_place(
                merged[-1], current, config.merge_radius_m, use_locality=not jumped
            ):
                merged[-1] = merged[-1] + current
                continue
        merged.append(current)
    return merged


def _draft(segment_: _Segment) -> EpisodeDraft:
    return EpisodeDraft(
        photo_hashes=tuple(p.content_hash for p in segment_),
        start=segment_[0].taken_at_utc,
        end=segment_[-1].taken_at_utc,
    )


def segment(photos: Sequence[SegmentPhoto], config: SegmenterConfig) -> list[EpisodeDraft]:
    ordered = _camera_sorted(photos)
    if not ordered:
        return []
    gaps = _gaps(ordered, config.min_gap_seconds)
    by_gap = _cut(ordered, _gap_split_indexes(gaps, config))
    by_gps: list[_Segment] = []
    jump_before: list[bool] = []
    for seg in by_gap:
        parts = _split_on_gps_jump(seg, config.gps_jump_m)
        by_gps.extend(parts)
        jump_before.extend([False] + [True] * (len(parts) - 1))
    return [_draft(seg) for seg in _merge_adjacent(by_gps, jump_before, config)]


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b)


def stable_ids(
    old: Mapping[int, frozenset[str]],
    new: Sequence[EpisodeDraft],
    min_jaccard: float = 0.5,
) -> list[int | None]:
    """For each new draft, the old episode id it keeps, or None for a new episode.

    Best overlaps are matched first; each old id is used once.
    """
    scored = sorted(
        (
            (_jaccard(photos, frozenset(draft.photo_hashes)), old_id, index)
            for index, draft in enumerate(new)
            for old_id, photos in old.items()
        ),
        key=lambda t: (-t[0], t[1], t[2]),
    )
    result: list[int | None] = [None] * len(new)
    used: set[int] = set()
    for score, old_id, index in scored:
        if score >= min_jaccard and old_id not in used and result[index] is None:
            result[index] = old_id
            used.add(old_id)
    return result
