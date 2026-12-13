"""Seeded synthetic world for scaled evaluation (ADR 0016, spec 09, ticket 9.3).

Ground truth comes first: episodes, the visits they imply, and the fact updates are drawn
before photos are cut from them. The truth never depends on the code under test. Document
numbers are fake and masked; a full number is never built. No files, images or DB here.
"""

import hashlib
import math
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pixelpal.perception.exif_time import TimeSource

VECTOR_DIM = 8
_TOPICS = 12
_POI_COUNT = 8
_DOC_TYPES = ("aadhaar", "pan", "passport")
_DOC_LABELS = {"aadhaar": "AADHAAR", "pan": "PAN", "passport": "PASSPORT"}
_SCREENSHOT_SHARE = 0.05
_DOC_SHARE = 0.10
_NO_GPS_SHARE = 0.10  # with screenshots (no GPS), about 15% of all photos have no GPS
_EXTRA_PERSON_SHARE = 0.30
_AVG_EPISODE_SIZE = 5
_MAX_IN_EPISODE_STEP_MIN = 40  # in-episode gaps stay small, so episodes stay whole
_MIN_EPISODE_GAP = timedelta(hours=3)
_GPS_NOISE_DEG = 1e-4  # about 11 m
_START = datetime(2025, 1, 1, 9, 0, tzinfo=UTC)


@dataclass(frozen=True)
class WorldPoi:
    poi_id: str
    lat: float  # fake point, not a real place
    lon: float


@dataclass(frozen=True)
class WorldPhoto:
    content_id: str
    taken_at_utc: datetime
    time_source: TimeSource
    camera: bool  # False for screenshots
    lat: float | None
    lon: float | None
    person_ids: tuple[str, ...]
    poi_id: str | None  # set for geotagged photos only, as in gallery.py
    ocr_text: str | None
    doc_type: str | None
    doc_masked_number: str | None
    image_vector: tuple[float, ...]


@dataclass(frozen=True)
class WorldEpisode:
    episode_id: str
    start_utc: datetime
    end_utc: datetime
    photo_ids: tuple[str, ...]
    poi_id: str
    person_ids: tuple[str, ...]
    month: str  # "YYYY-MM", UTC


@dataclass(frozen=True)
class FactUpdate:
    """A person's attribute that changes once. Used for knowledge_update questions."""

    person_id: str
    predicate: str
    old_value: str
    new_value: str
    changed_on_utc: datetime


@dataclass(frozen=True)
class World:
    photos: tuple[WorldPhoto, ...]  # sorted by time
    episodes: tuple[WorldEpisode, ...]  # sorted by time, never overlapping
    personas: tuple[str, ...]
    pois: tuple[WorldPoi, ...]
    visits: dict[tuple[str, str], tuple[str, ...]]  # (person_id, poi_id) -> episode ids
    last_seen: dict[str, datetime]  # person_id -> end of their latest episode
    updates: tuple[FactUpdate, ...]


def generate_world(seed: int, photos: int = 500, personas: int = 5, months: int = 12) -> World:
    if personas < 1 or months < 3 or photos < 3 * personas:
        raise ValueError("need personas >= 1, months >= 3, and photos >= 3 per persona")
    rng = random.Random(seed)
    persona_ids = tuple(f"p_{i:02d}" for i in range(personas))
    pois = _make_pois(rng)
    # Round robin over episodes puts every persona in 3+ episodes spread across the year.
    episode_count = max(3 * personas, round(photos / _AVG_EPISODE_SIZE))
    sizes = _episode_sizes(rng, photos, episode_count)
    spacing = timedelta(days=30 * months) / episode_count
    episodes, world_photos = _build_episodes(rng, seed, sizes, persona_ids, pois, spacing)
    return World(
        photos=tuple(world_photos),
        episodes=tuple(episodes),
        personas=persona_ids,
        pois=pois,
        visits=_visits(episodes),
        last_seen=_last_seen(episodes),
        updates=_make_updates(rng, persona_ids, pois, months),
    )


def _make_pois(rng: random.Random) -> tuple[WorldPoi, ...]:
    origin_lat = 10.0 + rng.uniform(0.0, 1.0)
    origin_lon = 70.0 + rng.uniform(0.0, 1.0)
    return tuple(
        WorldPoi(
            f"poi_{i}",
            origin_lat + rng.uniform(0.0, 0.05),
            origin_lon + rng.uniform(0.0, 0.05),
        )
        for i in range(_POI_COUNT)
    )


def _episode_sizes(rng: random.Random, photos: int, episode_count: int) -> list[int]:
    base, extra = divmod(photos, episode_count)
    sizes = [base + (1 if i < extra else 0) for i in range(episode_count)]
    rng.shuffle(sizes)
    return sizes


def _build_episodes(
    rng: random.Random,
    seed: int,
    sizes: list[int],
    persona_ids: tuple[str, ...],
    pois: tuple[WorldPoi, ...],
    spacing: timedelta,
) -> tuple[list[WorldEpisode], list[WorldPhoto]]:
    episodes: list[WorldEpisode] = []
    world_photos: list[WorldPhoto] = []
    start = _START + timedelta(days=rng.randint(0, 30))
    for number, size in enumerate(sizes):
        poi = rng.choice(pois)
        cast = _cast(rng, persona_ids, number)
        episode, made = _build_episode(rng, seed, len(world_photos), number, size, start, poi, cast)
        episodes.append(episode)
        world_photos.extend(made)
        # Gap is at least 3 h, so episodes never overlap; the spread keeps them across the year.
        extra = timedelta(seconds=rng.uniform(0.0, 2 * spacing.total_seconds()))
        start = episode.end_utc + _MIN_EPISODE_GAP + extra
    return episodes, world_photos


def _cast(rng: random.Random, persona_ids: tuple[str, ...], number: int) -> tuple[str, ...]:
    chosen = {persona_ids[number % len(persona_ids)]}
    chosen.update(p for p in persona_ids if rng.random() < _EXTRA_PERSON_SHARE)
    return tuple(sorted(chosen))


def _build_episode(
    rng: random.Random,
    seed: int,
    first_index: int,
    number: int,
    size: int,
    start: datetime,
    poi: WorldPoi,
    cast: tuple[str, ...],
) -> tuple[WorldEpisode, list[WorldPhoto]]:
    times = _photo_times(rng, start, size)
    made = [_photo(rng, seed, first_index + k, taken, poi, cast) for k, taken in enumerate(times)]
    episode = WorldEpisode(
        episode_id=f"ep_{number:04d}",
        start_utc=times[0],
        end_utc=times[-1],
        photo_ids=tuple(p.content_id for p in made),
        poi_id=poi.poi_id,
        person_ids=cast,
        month=times[0].strftime("%Y-%m"),
    )
    return episode, made


def _photo_times(rng: random.Random, start: datetime, size: int) -> list[datetime]:
    times = [start]
    for _ in range(size - 1):
        times.append(times[-1] + timedelta(minutes=rng.randint(1, _MAX_IN_EPISODE_STEP_MIN)))
    return times


def _photo(
    rng: random.Random,
    seed: int,
    index: int,
    taken: datetime,
    poi: WorldPoi,
    cast: tuple[str, ...],
) -> WorldPhoto:
    kind = _kind(rng.random())
    content_id = _content_id(seed, index)
    vector = _vector(rng, rng.randrange(_TOPICS))
    if kind == "screenshot":
        return WorldPhoto(
            content_id=content_id,
            taken_at_utc=taken,
            time_source="filename",
            camera=False,
            lat=None,
            lon=None,
            person_ids=(),
            poi_id=None,
            ocr_text=None,
            doc_type=None,
            doc_masked_number=None,
            image_vector=vector,
        )
    lat, lon = _gps(rng, poi)
    document = _document(rng) if kind == "document" else None
    return WorldPhoto(
        content_id=content_id,
        taken_at_utc=taken,
        time_source="exif_offset",
        camera=True,
        lat=lat,
        lon=lon,
        person_ids=cast,
        poi_id=poi.poi_id if lat is not None else None,
        ocr_text=document[2] if document else None,
        doc_type=document[0] if document else None,
        doc_masked_number=document[1] if document else None,
        image_vector=vector,
    )


def _kind(roll: float) -> str:
    if roll < _SCREENSHOT_SHARE:
        return "screenshot"
    if roll < _SCREENSHOT_SHARE + _DOC_SHARE:
        return "document"
    return "camera"


def _gps(rng: random.Random, poi: WorldPoi) -> tuple[float | None, float | None]:
    if rng.random() < _NO_GPS_SHARE:
        return None, None
    return (
        poi.lat + rng.uniform(-_GPS_NOISE_DEG, _GPS_NOISE_DEG),
        poi.lon + rng.uniform(-_GPS_NOISE_DEG, _GPS_NOISE_DEG),
    )


def _document(rng: random.Random) -> tuple[str, str, str]:
    """Return (doc_type, masked number, OCR text). Only the masked form is ever built."""
    doc_type = rng.choice(_DOC_TYPES)
    masked = f"XXXX XXXX {rng.randrange(10_000):04d}"
    return doc_type, masked, f"{_DOC_LABELS[doc_type]} SPECIMEN {masked}"


def _vector(rng: random.Random, topic: int) -> tuple[float, ...]:
    # The topic centre is fixed by the topic id; small per-photo noise makes photos differ.
    centre = random.Random(1_000 + topic)
    values = [centre.gauss(0.0, 1.0) + rng.gauss(0.0, 0.1) for _ in range(VECTOR_DIM)]
    return _unit(values)


def _unit(values: list[float]) -> tuple[float, ...]:
    norm = math.sqrt(sum(v * v for v in values))
    return tuple(v / norm for v in values)


def _content_id(seed: int, index: int) -> str:
    return hashlib.sha256(f"world:{seed}:{index}".encode()).hexdigest()


def _visits(episodes: list[WorldEpisode]) -> dict[tuple[str, str], tuple[str, ...]]:
    found: dict[tuple[str, str], list[str]] = {}
    for episode in episodes:
        for person in episode.person_ids:
            found.setdefault((person, episode.poi_id), []).append(episode.episode_id)
    return {key: tuple(ids) for key, ids in found.items()}


def _last_seen(episodes: list[WorldEpisode]) -> dict[str, datetime]:
    last: dict[str, datetime] = {}
    for episode in episodes:
        for person in episode.person_ids:
            last[person] = max(episode.end_utc, last.get(person, episode.end_utc))
    return last


def _make_updates(
    rng: random.Random,
    persona_ids: tuple[str, ...],
    pois: tuple[WorldPoi, ...],
    months: int,
) -> tuple[FactUpdate, ...]:
    updates: list[FactUpdate] = []
    for person in persona_ids:
        old, new = rng.sample(pois, 2)
        changed = _START + timedelta(days=rng.randint(30, 30 * months - 30))
        updates.append(FactUpdate(person, "gym_poi", old.poi_id, new.poi_id, changed))
    return tuple(updates)
