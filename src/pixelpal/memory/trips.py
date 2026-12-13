"""Group episodes into trips (ADR 0018; architecture.md section 7.2 step 6).

A trip is a run of consecutive episodes far from the confirmed home, with small gaps between them.
Pure logic: no DB, no I/O. Coordinates are inputs only and never appear in messages or titles.
"""

from collections import Counter
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict

from pixelpal.config import Settings
from pixelpal.perception.geo import GeoPoint, haversine_m

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)  # fixed English names: strftime("%B") depends on the OS locale


class TripEpisode(BaseModel):
    model_config = ConfigDict(frozen=True)

    episode_id: int
    start: datetime
    end: datetime
    lat: float | None = None
    lon: float | None = None
    locality: str | None = None


class HomeCentre(BaseModel):
    model_config = ConfigDict(frozen=True)

    lat: float
    lon: float


class TripDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    episode_ids: tuple[int, ...]
    start: datetime
    end: datetime
    title: str


class TripConfig(BaseModel):
    """Start values (ADR 0018); tune after a real run."""

    model_config = ConfigDict(frozen=True)

    min_distance_km: float = 75.0
    max_gap: timedelta = timedelta(days=2)
    min_episodes: int = 2
    min_span: timedelta = timedelta(days=1)

    @classmethod
    def from_settings(cls, settings: Settings) -> "TripConfig":
        return cls(
            min_distance_km=settings.trip_min_distance_km,
            max_gap=timedelta(days=settings.trip_max_gap_days),
            min_episodes=settings.trip_min_episodes,
            min_span=timedelta(days=settings.trip_min_span_days),
        )


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return haversine_m(GeoPoint(lat=lat1, lon=lon1), GeoPoint(lat=lat2, lon=lon2)) / 1000.0


def _far_from_home(episode: TripEpisode, home: HomeCentre, config: TripConfig) -> bool:
    if episode.lat is None or episode.lon is None:
        return False
    distance = _haversine_km(home.lat, home.lon, episode.lat, episode.lon)
    return distance > config.min_distance_km


def group_trips(
    episodes: list[TripEpisode], home: HomeCentre | None, config: TripConfig
) -> list[TripDraft]:
    if home is None:
        return []
    runs: list[list[TripEpisode]] = []
    for episode in sorted(episodes, key=lambda e: e.start):
        if not _far_from_home(episode, home, config):
            runs.append([])  # a near or unlocated episode breaks the run
            continue
        if runs and runs[-1] and episode.start - runs[-1][-1].end <= config.max_gap:
            runs[-1].append(episode)
        else:
            runs.append([episode])
    return [_draft(run) for run in runs if run and _long_enough(run, config)]


def _long_enough(run: list[TripEpisode], config: TripConfig) -> bool:
    return len(run) >= config.min_episodes or run[-1].end - run[0].start >= config.min_span


def _title(run: list[TripEpisode]) -> str:
    when = f"{MONTHS[run[0].start.month - 1]} {run[0].start.year}"
    counts = Counter(e.locality for e in run if e.locality)
    if not counts:
        return f"Trip, {when}"
    # Ties go to the first locality seen, so the title is stable.
    locality = max(counts, key=lambda name: counts[name])
    return f"Trip to {locality}, {when}"


def _draft(run: list[TripEpisode]) -> TripDraft:
    return TripDraft(
        episode_ids=tuple(e.episode_id for e in run),
        start=run[0].start,
        end=run[-1].end,
        title=_title(run),
    )
