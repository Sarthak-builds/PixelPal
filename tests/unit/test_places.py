import socket
from pathlib import Path

import pytest
from places_fixture import (
    FAR_AWAY,
    LOCALITIES,
    NEAR_CAFE,
    POIS,
    fake_reference,
    load_reference,
)
from scripts.build_reference import write_reference_file

from pixelpal.config import Settings
from pixelpal.perception.geo import GeoPoint
from pixelpal.perception.places import (
    ReferenceData,
    lookup_locality,
    lookup_places,
)


def test_nearest_locality_returned_when_point_inside_radius() -> None:
    locality = lookup_locality(NEAR_CAFE, fake_reference(), settings=Settings())

    assert locality is not None
    assert locality.name == "Fakeville"
    assert 300 < locality.distance_m < 400


def test_no_locality_returned_when_point_outside_radius() -> None:
    assert lookup_locality(FAR_AWAY, fake_reference(), settings=Settings()) is None


def test_poi_query_returns_sorted_by_distance_when_several_pois_are_near() -> None:
    found = lookup_places(NEAR_CAFE, fake_reference(), settings=Settings())

    assert [c.name for c in found] == ["Fake Cafe", "Fake Diner", "Fake Park"]
    distances = [c.distance_m for c in found]
    assert distances == sorted(distances)
    assert 15 < distances[0] < 25
    assert found[0].category == "cafe"
    assert found[0].locality == "Fakeville"


def test_poi_query_returns_only_top_k_when_more_inside_radius() -> None:
    found = lookup_places(NEAR_CAFE, fake_reference(), settings=Settings(places_top_k=2))

    assert [c.name for c in found] == ["Fake Cafe", "Fake Diner"]


def test_poi_query_skips_poi_when_outside_radius() -> None:
    found = lookup_places(NEAR_CAFE, fake_reference(), settings=Settings(places_poi_radius_m=50.0))

    assert [c.name for c in found] == ["Fake Cafe"]


def test_poi_query_returns_empty_when_no_poi_in_radius() -> None:
    assert lookup_places(FAR_AWAY, fake_reference(), settings=Settings()) == []


def test_lookup_works_when_reference_is_empty() -> None:
    empty = ReferenceData.from_records([], [])

    assert lookup_places(NEAR_CAFE, empty, settings=Settings()) == []
    assert lookup_locality(NEAR_CAFE, empty, settings=Settings()) is None


def test_lookup_makes_no_network_call_when_socket_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("network access in place lookup")

    # A guard on the socket layer: any connection or name lookup fails the test.
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)

    assert lookup_places(NEAR_CAFE, fake_reference(), settings=Settings())
    assert lookup_locality(NEAR_CAFE, fake_reference(), settings=Settings())


def test_reference_file_loads_read_only_and_answers_when_written(tmp_path: Path) -> None:
    path = tmp_path / "reference.sqlite"
    write_reference_file(path, POIS, LOCALITIES)

    loaded = load_reference(path)

    found = lookup_places(NEAR_CAFE, loaded, settings=Settings())
    assert [c.name for c in found] == ["Fake Cafe", "Fake Diner", "Fake Park"]
    assert lookup_locality(GeoPoint(lat=0.5, lon=0.5), loaded, settings=Settings()) is not None
