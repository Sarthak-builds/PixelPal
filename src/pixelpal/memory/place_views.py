"""Read-only summaries of places and episodes for the CLI. Counts and names only, no coordinates."""

from dataclasses import dataclass

import sqlcipher3

from pixelpal.db.sql import load_sql

NO_LIMIT = -1  # SQLite: a negative limit means all rows


@dataclass(frozen=True)
class PlaceSummary:
    id: int
    name: str
    kind: str
    episodes: int
    photos: int


@dataclass(frozen=True)
class PlaceCoverage:
    locality_only_photos: int
    no_place_photos: int


@dataclass(frozen=True)
class EpisodeSummary:
    id: int
    start_utc: str
    end_utc: str
    photos: int
    place: str | None
    people: int


def list_places(conn: sqlcipher3.Connection, limit: int | None = None) -> list[PlaceSummary]:
    rows = conn.execute(
        load_sql("internal/select_places_summary.sql"), (NO_LIMIT if limit is None else limit,)
    ).fetchall()
    return [PlaceSummary(int(r[0]), r[1], r[2], int(r[3]), int(r[4])) for r in rows]


def place_coverage(conn: sqlcipher3.Connection) -> PlaceCoverage:
    row = conn.execute(load_sql("internal/select_place_coverage.sql")).fetchone()
    return PlaceCoverage(int(row[0]), int(row[1]))


def list_episodes(conn: sqlcipher3.Connection, limit: int | None = None) -> list[EpisodeSummary]:
    rows = conn.execute(
        load_sql("internal/select_episodes_summary.sql"), (NO_LIMIT if limit is None else limit,)
    ).fetchall()
    return [EpisodeSummary(int(r[0]), r[1], r[2], int(r[3]), r[4], int(r[5])) for r in rows]
