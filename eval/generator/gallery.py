"""Injected place and episode observations for the synthetic gallery (ADR 0016, spec 05, 5.4).

No files, no images, no DB. Each photo is plain L0 data: content id, UTC time, time source,
camera flag, optional fake point, optional face person ids. The plan below is the truth: the
episode boundaries and the true POI of each geotagged photo come from it, never from the
code under test. Times follow the plan exactly. The seed moves the start day, the map origin
(a fake point), small GPS noise, face choices, and content ids.
"""

import hashlib
import math
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from pixelpal.perception.exif_time import TimeSource

_METRES_PER_DEGREE = 111_320.0
_GPS_NOISE_M = 15.0  # well under the 100 m POI radius
_PEOPLE = ("p_asha", "p_ravi", "p_meera")

# POI offsets from the fake origin, in metres (east, north). Market to station is 2 km.
_POIS: dict[str, tuple[float, float]] = {
    "poi_cafe": (0.0, 0.0),
    "poi_park": (300.0, 0.0),
    "poi_market": (1000.0, 500.0),
    "poi_station": (3000.0, 500.0),
}


@dataclass(frozen=True)
class GalleryPhoto:
    content_id: str
    taken_at_utc: datetime
    time_source: TimeSource
    camera: bool  # False for screenshots and filename-timed photos
    lat: float | None
    lon: float | None
    person_ids: tuple[str, ...]


@dataclass(frozen=True)
class Gallery:
    photos: tuple[GalleryPhoto, ...]  # sorted by time
    boundaries: tuple[datetime, ...]  # first photo time of each episode after the first
    poi_truth: dict[str, str]  # content_id -> true POI, geotagged photos only
    poi_points: dict[str, tuple[float, float]] = field(default_factory=dict)  # POI -> fake point


@dataclass(frozen=True)
class _Run:
    """Camera photos at one place (or none), `count` of them, `step` apart."""

    poi: str | None
    count: int
    step: timedelta
    gap_before: timedelta  # from the last photo of the previous run
    boundary: bool  # truth: a new episode starts at this run
    no_gps_at: tuple[int, ...] = ()  # photo indexes with no GPS inside a geotagged run


_MIN = timedelta(minutes=1)
_S = timedelta(seconds=1)
_H = timedelta(hours=1)

# Hard cases: 4 min 50 s gap kept inside one episode; 5 min 10 s gap that splits; 5 h 55 min
# and 6 h 05 min gaps that split; a 2 km jump after an 8 min gap; same place 1 h 30 min apart
# (merged); a no-GPS run 1 h 30 min before a geotagged run (not merged); one no-GPS photo.
_PLAN: tuple[_Run, ...] = (
    _Run("poi_cafe", 4, _MIN, timedelta(0), False),
    _Run("poi_cafe", 4, _MIN, 4 * _MIN + 50 * _S, False),  # same episode as the run above
    _Run("poi_park", 6, 45 * _S, 5 * _MIN + 10 * _S, True, no_gps_at=(2,)),
    _Run("poi_market", 4, _MIN, 5 * _H + 55 * _MIN, True),
    _Run("poi_market", 4, _MIN, 1 * _H + 30 * _MIN, False),  # same place, under 2 h: merged
    _Run("poi_market", 5, _MIN, 6 * _H + 5 * _MIN, True),
    _Run("poi_station", 4, _MIN, 8 * _MIN, True),  # 2 km jump
    _Run(None, 3, _MIN, 3 * _H, True),  # camera photos with no GPS
    _Run("poi_cafe", 3, _MIN, 1 * _H + 30 * _MIN, True),  # no GPS on the other side: no merge
)

# Photos outside episodes, as (offset from start in minutes, filename-timed?). Some land in
# long gaps and inside episodes, to prove they neither bridge nor split anything.
_OTHERS = ((2.5, False), (30.0, True), (200.0, False), (900.0, True), (1500.0, False))


def _content_id(seed: int, index: int) -> str:
    return hashlib.sha256(f"gallery:{seed}:{index}".encode()).hexdigest()[:32]


def _point_at(origin: tuple[float, float], east: float, north: float) -> tuple[float, float]:
    lat = origin[0] + north / _METRES_PER_DEGREE
    lon = origin[1] + east / (_METRES_PER_DEGREE * math.cos(math.radians(origin[0])))
    return lat, lon


def _point(rng: random.Random, origin: tuple[float, float], poi: str) -> tuple[float, float]:
    east, north = _POIS[poi]
    east += rng.uniform(-_GPS_NOISE_M, _GPS_NOISE_M)
    north += rng.uniform(-_GPS_NOISE_M, _GPS_NOISE_M)
    return _point_at(origin, east, north)


def _cast(rng: random.Random) -> tuple[str, ...]:
    return tuple(sorted(rng.sample(_PEOPLE, rng.randint(1, len(_PEOPLE)))))


def generate_gallery(seed: int) -> Gallery:
    rng = random.Random(seed)
    origin = (10.0 + rng.uniform(0.0, 1.0), 70.0 + rng.uniform(0.0, 1.0))  # fake, mid-sea
    clock = datetime(2025, 3, 1, 9, 0, tzinfo=UTC) + timedelta(days=rng.randint(0, 200))
    start = clock
    photos: list[GalleryPhoto] = []
    boundaries: list[datetime] = []
    truth: dict[str, str] = {}
    cast: tuple[str, ...] = ()
    for run_index, run in enumerate(_PLAN):
        if run_index:
            clock += run.gap_before
        if run.boundary:
            boundaries.append(clock)
            cast = _cast(rng)
        elif not cast:
            cast = _cast(rng)
        for i in range(run.count):
            if i:
                clock += run.step
            point = (
                _point(rng, origin, run.poi)
                if run.poi is not None and i not in run.no_gps_at
                else None
            )
            people = tuple(p for p in cast if rng.random() < 0.8)
            photo = GalleryPhoto(
                _content_id(seed, len(photos)),
                clock,
                "exif_offset",
                True,
                point[0] if point else None,
                point[1] if point else None,
                people,
            )
            photos.append(photo)
            if point is not None and run.poi is not None:
                truth[photo.content_id] = run.poi
    for minutes, by_name in _OTHERS:
        photos.append(
            GalleryPhoto(
                _content_id(seed, len(photos)),
                start + timedelta(minutes=minutes),
                "filename" if by_name else "mtime",
                False,
                None,
                None,
                (),
            )
        )
    photos.sort(key=lambda p: (p.taken_at_utc, p.content_id))
    poi_points = {poi: _point_at(origin, east, north) for poi, (east, north) in _POIS.items()}
    return Gallery(tuple(photos), tuple(boundaries), truth, poi_points)
