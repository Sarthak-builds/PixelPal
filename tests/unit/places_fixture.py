"""A tiny FAKE reference set for place lookup tests. All names and coordinates are made up.

The same data also exists as source files in tests/fixtures/reference/ (GeoNames TSV and OSM
GeoJSON lines), so a test can check that the build script turns them into the same answers.
Base point (0.5, 0.5) is in the open sea: no real place is near it.
"""

from pathlib import Path

from pixelpal.db.reference import read_reference_records
from pixelpal.perception.geo import GeoPoint
from pixelpal.perception.places import ReferenceData
from pixelpal.reference_records import LocalityRecord, PoiRecord

POIS = [
    PoiRecord(
        id=1, source_id="node/9001", name="Fake Hotel", category="hotel", lat=0.50200, lon=0.50000
    ),
    PoiRecord(
        id=2, source_id="node/9002", name="Fake Gym", category="gym", lat=0.50000, lon=0.50099
    ),
    PoiRecord(
        id=3, source_id="node/9003", name="Fake Cafe", category="cafe", lat=0.50000, lon=0.50000
    ),
    PoiRecord(
        id=4, source_id="node/9004", name="Fake Park", category="park", lat=0.50000, lon=0.49950
    ),
    PoiRecord(
        id=5,
        source_id="node/9005",
        name="Fake Diner",
        category="restaurant",
        lat=0.50000,
        lon=0.50078,
    ),
]
LOCALITIES = [
    LocalityRecord(geoname_id=1003, name="Nowhereburg", lat=0.60000, lon=0.60000),
    LocalityRecord(geoname_id=1001, name="Fakeville", lat=0.50300, lon=0.50000),
    LocalityRecord(geoname_id=1002, name="Farton", lat=0.52000, lon=0.50000),
]

# About 20 m from the cafe, 67 m from the diner, 76 m from the park, 90 m from the gym.
NEAR_CAFE = GeoPoint(lat=0.5, lon=0.50018)
# Far from every fake locality.
FAR_AWAY = GeoPoint(lat=0.56, lon=0.56)


def fake_reference() -> ReferenceData:
    return ReferenceData.from_records(POIS, LOCALITIES)


def load_reference(path: Path) -> ReferenceData:
    """Read a reference file as the CLI does: `db/` reads records, `perception/` looks up."""
    records = read_reference_records(path)
    return ReferenceData.from_records(records.pois, records.localities)
