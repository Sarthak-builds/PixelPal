"""Build the read-only reference file from local GeoNames and OSM files (ADR 0006, 0018).

Run once by the owner:
    uv run python -m scripts.build_reference GEONAMES.tsv OSM.jsonl OUT.sqlite

Reads local files only. It makes no network call: download the dumps yourself.
- GeoNames: tab-separated dump (cities or allCountries). Keeps India (`IN`) populated places.
- OSM: GeoJSON lines (one Feature per line). Keeps named Points in the categories below.
"""

import argparse
import json
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path

from pixelpal.db.sql import load_sql
from pixelpal.perception.places import LocalityRecord, PoiRecord

_COUNTRY = "IN"
_POPULATED_PLACE = "P"
# (tag key, tag value) -> category. Categories: cafe, restaurant, park, gym, hotel (spec 05).
_OSM_CATEGORIES = {
    ("amenity", "cafe"): "cafe",
    ("amenity", "restaurant"): "restaurant",
    ("leisure", "park"): "park",
    ("leisure", "fitness_centre"): "gym",
    ("amenity", "gym"): "gym",
    ("tourism", "hotel"): "hotel",
}


def parse_geonames(lines: Iterable[str]) -> Iterator[LocalityRecord]:
    for line in lines:
        columns = line.rstrip("\n").split("\t")
        if len(columns) < 9 or columns[8] != _COUNTRY or columns[6] != _POPULATED_PLACE:
            continue
        yield LocalityRecord(
            geoname_id=int(columns[0]),
            name=columns[1],
            lat=float(columns[4]),
            lon=float(columns[5]),
        )


def parse_osm_pois(lines: Iterable[str]) -> Iterator[PoiRecord]:
    """`id` follows file order and may renumber. `source_id` is the OSM key and stays stable."""
    next_id = 1
    for line in lines:
        if not line.strip():
            continue
        feature = json.loads(line)
        geometry = feature.get("geometry") or {}
        properties = feature.get("properties") or {}
        if geometry.get("type") != "Point" or not properties.get("name"):
            continue
        category = next(
            (c for (key, value), c in _OSM_CATEGORIES.items() if properties.get(key) == value),
            None,
        )
        if category is None:
            continue
        lon, lat = geometry["coordinates"][:2]
        source_id = feature.get("id") or f"{properties['name']}@{lat:.6f},{lon:.6f}"
        yield PoiRecord(
            id=next_id,
            source_id=str(source_id),
            name=properties["name"],
            category=category,
            lat=lat,
            lon=lon,
        )
        next_id += 1


def write_reference_file(
    out: Path, pois: Iterable[PoiRecord], localities: Iterable[LocalityRecord]
) -> None:
    out.unlink(missing_ok=True)
    connection = sqlite3.connect(out)
    try:
        connection.executescript(load_sql("reference/schema.sql"))
        connection.executemany(
            load_sql("reference/insert_poi.sql"),
            [(p.id, p.source_id, p.name, p.category, p.lat, p.lon) for p in pois],
        )
        connection.executemany(
            load_sql("reference/insert_locality.sql"),
            [(x.geoname_id, x.name, x.lat, x.lon) for x in localities],
        )
        connection.commit()
    finally:
        connection.close()


def build_reference(geonames: Path, osm: Path, out: Path) -> None:
    with geonames.open(encoding="utf-8") as g, osm.open(encoding="utf-8") as o:
        write_reference_file(out, list(parse_osm_pois(o)), list(parse_geonames(g)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("geonames", type=Path)
    parser.add_argument("osm", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    build_reference(args.geonames, args.osm, args.out)


if __name__ == "__main__":
    main()
