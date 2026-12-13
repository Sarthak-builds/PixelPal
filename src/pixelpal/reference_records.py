"""Plain records of the place reference file (ADR 0006, 0018).

A neutral module: `db/` fills them, `perception/` looks them up. Neither layer imports the other.
"""

from pydantic import BaseModel, ConfigDict


class PoiRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int  # sequential, may renumber on a rebuild: never store it
    source_id: str  # the OSM key (for example node/123): stable across rebuilds
    name: str
    category: str
    lat: float
    lon: float


class LocalityRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    geoname_id: int
    name: str
    lat: float
    lon: float


class ReferenceRecords(BaseModel):
    model_config = ConfigDict(frozen=True)

    pois: tuple[PoiRecord, ...]
    localities: tuple[LocalityRecord, ...]
