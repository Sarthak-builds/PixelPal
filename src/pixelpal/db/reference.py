"""Read the place reference file (ADR 0006, 0018).

This file is not the user database: it is a separate, unencrypted file with public data only
(GeoNames, OSM). It is opened read-only. `db/` is the one place that opens a database (ADR 0004).
"""

import sqlite3
from pathlib import Path

from pixelpal.db.sql import load_sql
from pixelpal.reference_records import LocalityRecord, PoiRecord, ReferenceRecords


def read_reference_records(path: Path) -> ReferenceRecords:
    """Read the file built by scripts/build_reference.py. Opened read-only (`mode=ro`)."""
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        pois = tuple(
            PoiRecord(id=r[0], source_id=r[1], name=r[2], category=r[3], lat=r[4], lon=r[5])
            for r in connection.execute(load_sql("reference/select_pois.sql"))
        )
        localities = tuple(
            LocalityRecord(geoname_id=r[0], name=r[1], lat=r[2], lon=r[3])
            for r in connection.execute(load_sql("reference/select_localities.sql"))
        )
    finally:
        connection.close()
    return ReferenceRecords(pois=pois, localities=localities)
