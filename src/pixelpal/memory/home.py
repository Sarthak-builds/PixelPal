"""Home proposal from night-time photos (ADR 0018; architecture.md section 7.3).

Concept: home is where the owner sleeps. Keep camera photos taken at local night, cluster them
with DBSCAN (density clustering, Ester et al. 1996) over haversine distance, and pick the cluster
with the most distinct nights. Photo count is not used to rank: one long party must not beat
five quiet evenings. The result is only a proposal; the owner confirms it (ADR 0011 pattern).

Pure module: no DB, no network. The haversine here is private on purpose; ticket 5.2 adds
`perception/geo.py` and the merge removes this copy. No coordinate goes to a message or a log.
"""

import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict

EARTH_RADIUS_M = 6_371_000.0
M_PER_DEG_LAT = 111_320.0
MIN_COS_LAT = 0.01  # keeps grid cells finite near the poles


class HomeConfig(BaseModel):
    """Start values; the owner tunes them after a real run."""

    model_config = ConfigDict(frozen=True)

    home_tz: str = "Asia/Kolkata"
    night_start_hour: int = 20
    night_end_hour: int = 5
    eps_m: float = 200.0
    min_samples: int = 3
    min_nights: int = 5
    max_evidence: int = 20


class HomePoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    content_hash: str
    taken_at_utc: datetime
    lat: float
    lon: float


class HomeProposal(BaseModel):
    model_config = ConfigDict(frozen=True)

    lat: float
    lon: float
    distinct_nights: int
    photo_count: int
    evidence_hashes: tuple[str, ...]


def _haversine_m(a: HomePoint, b: HomePoint) -> float:
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dphi = p2 - p1
    dlam = math.radians(b.lon - a.lon)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlam / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def _night_of(taken_at_utc: datetime, config: HomeConfig) -> date | None:
    """Local date of the evening the night began, or None when the time is not at night."""
    local = taken_at_utc.astimezone(ZoneInfo(config.home_tz))
    if local.hour >= config.night_start_hour:
        return local.date()
    if local.hour < config.night_end_hour:
        return local.date() - timedelta(days=1)
    return None


def _neighbours(points: list[HomePoint], eps_m: float) -> list[list[int]]:
    """Indexes within eps_m of each point (itself included), found through a grid pre-filter."""
    max_lat = max(abs(p.lat) for p in points)
    cos_lat = max(math.cos(math.radians(max_lat)), MIN_COS_LAT)
    lat_cell = eps_m / M_PER_DEG_LAT
    lon_cell = lat_cell / cos_lat  # widest cell in degrees, so the pre-filter never misses
    cells: dict[tuple[int, int], list[int]] = defaultdict(list)
    keys = [(math.floor(p.lat / lat_cell), math.floor(p.lon / lon_cell)) for p in points]
    for i, key in enumerate(keys):
        cells[key].append(i)
    result: list[list[int]] = []
    for i, (ky, kx) in enumerate(keys):
        near = [
            j
            for dy in (-1, 0, 1)
            for dx in (-1, 0, 1)
            for j in cells.get((ky + dy, kx + dx), [])
            if _haversine_m(points[i], points[j]) <= eps_m
        ]
        result.append(near)
    return result


def _dbscan(points: list[HomePoint], eps_m: float, min_samples: int) -> list[list[int]]:
    """Clusters as index lists; noise points are left out."""
    neigh = _neighbours(points, eps_m)
    label = [-1] * len(points)
    clusters: list[list[int]] = []
    for start in range(len(points)):
        if label[start] != -1 or len(neigh[start]) < min_samples:
            continue
        cid = len(clusters)
        label[start] = cid
        members = [start]
        queue = [start]
        while queue:
            for j in neigh[queue.pop()]:
                if label[j] != -1:
                    continue
                label[j] = cid
                members.append(j)
                if len(neigh[j]) >= min_samples:  # only core points extend the cluster
                    queue.append(j)
        clusters.append(members)
    return clusters


def propose_home(points: list[HomePoint], config: HomeConfig) -> HomeProposal | None:
    """The night cluster with the most distinct nights, or None under `min_nights`."""
    nights = {p.content_hash: _night_of(p.taken_at_utc, config) for p in points}
    night_points = [p for p in points if nights[p.content_hash] is not None]
    if not night_points:
        return None
    best: tuple[int, int, list[HomePoint]] | None = None
    for members in _dbscan(night_points, config.eps_m, config.min_samples):
        cluster = [night_points[i] for i in members]
        distinct = len({nights[p.content_hash] for p in cluster})
        if best is None or (distinct, len(cluster)) > best[:2]:
            best = (distinct, len(cluster), cluster)
    if best is None or best[0] < config.min_nights:
        return None
    distinct, count, cluster = best
    ordered = sorted(cluster, key=lambda p: (p.taken_at_utc, p.content_hash))
    return HomeProposal(
        lat=sum(p.lat for p in cluster) / count,
        lon=sum(p.lon for p in cluster) / count,
        distinct_nights=distinct,
        photo_count=count,
        evidence_hashes=tuple(p.content_hash for p in ordered[: config.max_evidence]),
    )
