import asyncio
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore, make_jpeg
from places_fixture import NEAR_CAFE, fake_reference

from pixelpal.config import Settings
from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import PLACES_MODEL_ID, STAGE_PLACES, requeue
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import ExifResult, ExifStage, PlaceStage
from pixelpal.ingest.workers import StageReport, run_stage
from pixelpal.memory.corrections import apply_correction_conn
from pixelpal.memory.places_fuse import PlaceScoringConfig
from pixelpal.perception.exif_time import resolve_time
from pixelpal.perception.geo import GeoPoint
from pixelpal.perception.geo_tags import GeoTags

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)
# About 43 m from the cafe and from the diner: two near candidates, no clear leader.
BETWEEN = GeoPoint(lat=0.5, lon=0.50039)


@pytest.fixture
def db(tmp_path: Path) -> tuple[Path, str]:
    db_path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    return db_path, store.key


@pytest.fixture
def writer(db: tuple[Path, str]) -> Iterator[Writer]:
    with Writer(*db) as active:
        yield active


def add_photo(tmp_path: Path, writer: Writer, point: GeoPoint | None) -> str:
    """Scan one photo and store its GPS as the `exif` stage would. Returns its hash."""
    folder = tmp_path / "photos"
    folder.mkdir()
    path = folder / "a.jpg"
    path.write_bytes(make_jpeg(taken="2026:11:14 18:30:05", offset="+05:30"))
    old = NOW.timestamp() - 3600
    os.utime(path, (old, old))
    scan_folders([folder], writer, NOW)

    def set_gps(conn: sqlcipher3.Connection) -> str:
        (content_hash,) = conn.execute("select content_hash from photos").fetchone()
        if point is not None:
            conn.execute(
                "update photos set gps_lat = ?, gps_lon = ? where content_hash = ?",
                (point.lat, point.lon, content_hash),
            )
        return str(content_hash)

    return writer.submit(set_gps).result()


def run_places(writer: Writer) -> StageReport:
    stage = PlaceStage(reference=fake_reference(), settings=Settings())
    return asyncio.run(run_stage(writer, stage, lambda: NOW))


def rows(db: tuple[Path, str], sql: str) -> list[tuple[object, ...]]:
    conn = open_encrypted(*db)
    try:
        return [tuple(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_place_candidates_stored_best_first_when_several_pois_are_near(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, NEAR_CAFE)

    run_places(writer)

    got = rows(db, "select rank, poi_key, name from place_candidates order by rank")
    assert got == [
        (1, "node/9003", "Fake Cafe"),
        (2, "node/9005", "Fake Diner"),
        (3, "node/9004", "Fake Park"),
    ]
    scores = [r[0] for r in rows(db, "select score from place_candidates order by rank")]
    assert scores == sorted(scores, reverse=True)


def test_place_is_poi_when_score_and_lead_pass(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, NEAR_CAFE)

    run_places(writer)

    assert rows(db, "select poi_key, locality from photo_places") == [("node/9003", "Fakeville")]


def test_locality_only_when_lead_too_small(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, BETWEEN)

    run_places(writer)

    assert rows(db, "select poi_key, locality from photo_places") == [(None, "Fakeville")]


def test_no_place_when_no_gps(tmp_path: Path, db: tuple[Path, str], writer: Writer) -> None:
    add_photo(tmp_path, writer, None)

    report = run_places(writer)

    assert (report.done, report.retry_later, report.gave_up, report.no_file) == (1, 0, 0, 0)
    assert rows(db, "select count(*) from photo_places") == [(0,)]
    assert rows(db, "select count(*) from place_candidates") == [(0,)]
    assert rows(db, f"select status from jobs where stage = '{STAGE_PLACES}'") == [("done",)]
    assert PLACES_MODEL_ID == "places-v1"


def test_places_rows_are_not_created_when_only_stage_runs(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, NEAR_CAFE)

    run_places(writer)

    assert rows(db, "select count(*) from places") == [(0,)]


def test_places_job_pending_again_when_exif_gps_changes(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, NEAR_CAFE)
    run_places(writer)
    stage = ExifStage(home_tz="UTC", now=lambda: NOW)
    moved = ExifResult(
        time=resolve_time(filename="a.jpg", exif={}, mtime_utc=NOW, home_tz="UTC"),
        geo=GeoTags(lat=0.6, lon=0.6, camera_make=None, camera_model=None),
    )

    writer.submit(lambda conn: stage.save(conn, _only_hash(conn), moved)).result()

    assert rows(db, f"select status from jobs where stage = '{STAGE_PLACES}'") == [("pending",)]


def _only_hash(conn: sqlcipher3.Connection) -> str:
    return str(conn.execute("select content_hash from photos").fetchone()[0])


# About 55 m from the fake locality Fakeville and 166 m from the nearest POI: outside the radius.
LOCALITY_ONLY_POINT = GeoPoint(lat=0.5035, lon=0.5)


def test_locality_only_photo_stored_when_no_poi_in_range(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, LOCALITY_ONLY_POINT)

    run_places(writer)

    assert rows(db, "select poi_key, locality from photo_places") == [(None, "Fakeville")]
    assert rows(db, "select count(*) from place_candidates") == [(0,)]
    assert rows(db, "select count(*) from places") == [(0,)]


def test_scoring_settings_override_choice_when_settings_change(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    add_photo(tmp_path, writer, NEAR_CAFE)  # cafe score is about 0.61: a POI with defaults
    settings = Settings(places_min_score=0.9)
    stage = PlaceStage(
        reference=fake_reference(),
        settings=settings,
        config=PlaceScoringConfig.from_settings(settings),
    )

    asyncio.run(run_stage(writer, stage, lambda: NOW))

    assert rows(db, "select poi_key, locality from photo_places") == [(None, "Fakeville")]


def test_user_place_beats_derived_place_when_stage_reruns(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    content_hash = add_photo(tmp_path, writer, NEAR_CAFE)
    run_places(writer)
    writer.submit(
        lambda conn: apply_correction_conn(
            conn, "set_place", now="2026-12-13T12:00:00Z", content_hash=content_hash, name="Gran"
        )
    ).result()
    writer.submit(
        lambda conn: requeue(conn, content_hash, STAGE_PLACES, PLACES_MODEL_ID, NOW)
    ).result()

    run_places(writer)

    assert rows(
        db, "select pp.poi_key, p.name from photo_places pp join places p on p.id = pp.place_id"
    ) == [(None, "Gran")]
