"""Great-circle distance and unit-sphere coordinates (spec 05; haversine formula).

Pure: no file, no DB, no network. A k-d tree measures straight-line (chord) distance, so a tree
over raw degrees gives wrong radii: a degree of longitude shrinks away from the equator. We map
each point to 3D on the unit sphere. A chord there is a monotone function of the arc, so a radius
in metres converts exactly to a chord radius.
"""

import math

from pydantic import BaseModel, ConfigDict, Field

EARTH_RADIUS_M = 6_371_008.8  # IUGG mean radius


class GeoPoint(BaseModel):
    """A latitude and longitude in degrees. Never log one (ADR 0018)."""

    model_config = ConfigDict(frozen=True)

    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)


def haversine_m(a: GeoPoint, b: GeoPoint) -> float:
    """Great-circle distance in metres."""
    lat_a, lat_b = math.radians(a.lat), math.radians(b.lat)
    d_lat = lat_b - lat_a
    d_lon = math.radians(b.lon - a.lon)
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(d_lon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def to_unit_xyz(point: GeoPoint) -> tuple[float, float, float]:
    """The point on the unit sphere. Feed these, not degrees, to a k-d tree."""
    lat, lon = math.radians(point.lat), math.radians(point.lon)
    return (math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat))


def chord_length_m(arc_m: float) -> float:
    """Straight-line length (metres, through the sphere) of an arc of `arc_m` metres."""
    return 2 * EARTH_RADIUS_M * math.sin(min(arc_m / EARTH_RADIUS_M, math.pi) / 2)
