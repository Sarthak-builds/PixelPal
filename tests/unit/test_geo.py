import math

from pixelpal.perception.geo import (
    EARTH_RADIUS_M,
    GeoPoint,
    chord_length_m,
    haversine_m,
    to_unit_xyz,
)


def test_haversine_is_zero_when_points_equal() -> None:
    point = GeoPoint(lat=0.5, lon=0.5)

    assert haversine_m(point, point) == 0.0


def test_haversine_matches_arc_length_when_one_degree_on_equator() -> None:
    one_degree = math.radians(1.0) * EARTH_RADIUS_M

    distance = haversine_m(GeoPoint(lat=0.0, lon=0.0), GeoPoint(lat=0.0, lon=1.0))

    assert math.isclose(distance, one_degree, rel_tol=1e-9)


def test_unit_xyz_has_length_one_when_any_point() -> None:
    x, y, z = to_unit_xyz(GeoPoint(lat=-33.0, lon=151.0))

    assert math.isclose(x * x + y * y + z * z, 1.0, rel_tol=1e-12)


def test_chord_distance_matches_haversine_when_converted_back() -> None:
    a = GeoPoint(lat=0.5, lon=0.5)
    b = GeoPoint(lat=0.5, lon=0.50099)
    xa, ya, za = to_unit_xyz(a)
    xb, yb, zb = to_unit_xyz(b)
    chord = math.dist((xa, ya, za), (xb, yb, zb))

    assert math.isclose(chord_length_m(haversine_m(a, b)), chord * EARTH_RADIUS_M, rel_tol=1e-9)
