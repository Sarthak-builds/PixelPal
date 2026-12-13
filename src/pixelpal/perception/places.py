"""Reverse lookup of POIs and localities from a read-only reference file (ADR 0006, 0018).

Pure lookup over in-memory k-d trees (spec 05; Bentley 1975, via scipy `cKDTree`). No DB access
and no network: `db/reference.py` reads the file and gives records to `from_records`. Place
scoring is ticket 5.3, not here.
"""

from collections.abc import Sequence

import numpy as np
from pydantic import BaseModel, ConfigDict
from scipy.spatial import cKDTree

from pixelpal.config import Settings
from pixelpal.perception.geo import (
    EARTH_RADIUS_M,
    GeoPoint,
    chord_length_m,
    haversine_m,
    to_unit_xyz,
)
from pixelpal.reference_records import LocalityRecord, PoiRecord


class Locality(BaseModel):
    model_config = ConfigDict(frozen=True)

    geoname_id: int
    name: str
    distance_m: float


class PlaceCandidate(BaseModel):
    model_config = ConfigDict(frozen=True)

    poi_id: int  # sequential id inside this reference file
    source_id: str  # stable key to store
    name: str
    category: str
    distance_m: float
    locality: str | None


def _xyz_array(points: Sequence[GeoPoint]) -> np.ndarray:
    return np.array([to_unit_xyz(p) for p in points], dtype=np.float64).reshape(-1, 3)


class ReferenceData:
    """POIs and localities with one k-d tree each, built on unit-sphere coordinates."""

    def __init__(self, pois: Sequence[PoiRecord], localities: Sequence[LocalityRecord]) -> None:
        self.pois = tuple(pois)
        self.localities = tuple(localities)
        self.poi_tree = cKDTree(_xyz_array([GeoPoint(lat=p.lat, lon=p.lon) for p in self.pois]))
        self.locality_tree = cKDTree(
            _xyz_array([GeoPoint(lat=x.lat, lon=x.lon) for x in self.localities])
        )

    @classmethod
    def from_records(
        cls, pois: Sequence[PoiRecord], localities: Sequence[LocalityRecord]
    ) -> "ReferenceData":
        return cls(pois, localities)


def lookup_locality(
    point: GeoPoint, reference: ReferenceData, *, settings: Settings | None = None
) -> Locality | None:
    """The nearest locality within `places_locality_radius_m`, or None."""
    config = settings or Settings()
    if not reference.localities:
        return None
    chord = _unit_chord(config.places_locality_radius_m)
    distance, index = reference.locality_tree.query(to_unit_xyz(point), distance_upper_bound=chord)
    if not np.isfinite(distance):
        return None
    found = reference.localities[int(index)]
    metres = haversine_m(point, GeoPoint(lat=found.lat, lon=found.lon))
    if metres > config.places_locality_radius_m:
        return None
    return Locality(geoname_id=found.geoname_id, name=found.name, distance_m=metres)


def lookup_places(
    point: GeoPoint, reference: ReferenceData, *, settings: Settings | None = None
) -> list[PlaceCandidate]:
    """POIs within `places_poi_radius_m`, nearest first, at most `places_top_k`."""
    config = settings or Settings()
    if not reference.pois:
        return []
    chord = _unit_chord(config.places_poi_radius_m)
    indexes: list[int] = reference.poi_tree.query_ball_point(to_unit_xyz(point), r=chord)
    locality = lookup_locality(point, reference, settings=config)
    measured = [
        (haversine_m(point, GeoPoint(lat=reference.pois[i].lat, lon=reference.pois[i].lon)), i)
        for i in indexes
    ]
    inside = sorted((m, i) for m, i in measured if m <= config.places_poi_radius_m)
    return [
        PlaceCandidate(
            poi_id=reference.pois[i].id,
            source_id=reference.pois[i].source_id,
            name=reference.pois[i].name,
            category=reference.pois[i].category,
            distance_m=metres,
            locality=locality.name if locality else None,
        )
        for metres, i in inside[: config.places_top_k]
    ]


def _unit_chord(arc_m: float) -> float:
    # The trees live on the unit sphere, so a radius in metres becomes a chord on that sphere.
    return chord_length_m(arc_m) / EARTH_RADIUS_M
