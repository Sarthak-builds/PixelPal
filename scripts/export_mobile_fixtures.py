"""Export mobile test fixtures from the synthetic world (phase 11, ticket 11.2).

GENERATED: run `uv run python -m scripts.export_mobile_fixtures`. Output goes to mobile/fixtures/
(git-ignored). Synthetic data only, with a TEST key that is not secret. Never run on a real gallery.

Writes four files into the output folder:
- synthetic.db: the A5 world as an encrypted SQLCipher file (key TEST_KEY_HEX).
- knn_probes.json: query vectors and the 5 nearest content ids the product KNN call returns.
- plan_rows.json: per intent, parameter sets and the rows the intent runners return.
- manifest.json: seed, row counts, migration count, the test key, and a note.
"""

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import sqlcipher3
from eval.arms import ARMS
from eval.generator.world import World, generate_world
from eval.world_db import (
    NOW,
    NOW_TEXT,
    Populate,
    _insert_ocr,
    _insert_persons,
    _insert_photos,
    _insert_places,
    _insert_self,
    _padded_unit,
    person_index,
)

from pixelpal.db.connection import open_encrypted
from pixelpal.db.migrate import load_migrations, migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.episodes import SegmenterConfig
from pixelpal.memory.episodes_persist import resegment
from pixelpal.memory.facts_episodes import derive_episode_facts
from pixelpal.memory.places_rows import rebuild_places
from pixelpal.query.find_photos import SearchFilters, _knn_ranking
from pixelpal.query.intents_episodes import RUNNERS, _params
from pixelpal.query.slots import build_gazetteer
from pixelpal.query.types import Slot, Slots, TimeRange

# TEST KEY: a fixed synthetic key for fixture files only. It is not a secret and is never used
# for a real gallery. The real key lives in the OS keyring.
TEST_KEY_HEX = "7e57" * 16
NOTE = "synthetic data, test key, not secret"
WORLD_PHOTOS = 120
WORLD_PERSONAS = 4
PROBE_COUNT = 10
NEIGHBOURS = 5
PLAN_CASES = 6
PLAN_WINDOW_DAYS = 30
ROW_COUNT_TABLES = (
    "photos",
    "persons",
    "face_assignments",
    "photo_text",
    "places",
    "episodes",
    "facts",
)
_REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class ExportResult:
    db_path: Path
    knn_probes_path: Path
    plan_rows_path: Path
    manifest_path: Path


def export(out_dir: Path, seed: int = 1) -> ExportResult:
    out_dir.mkdir(parents=True, exist_ok=True)
    world = generate_world(seed, photos=WORLD_PHOTOS, personas=WORLD_PERSONAS)
    db_path = out_dir / "synthetic.db"
    _write_encrypted_world(world, db_path)
    result = ExportResult(
        db_path=db_path,
        knn_probes_path=out_dir / "knn_probes.json",
        plan_rows_path=out_dir / "plan_rows.json",
        manifest_path=out_dir / "manifest.json",
    )
    conn = open_encrypted(db_path, TEST_KEY_HEX)
    try:
        probes = _knn_probes(conn, world, seed)
        plan = _plan_rows(conn, world)
        _write_json(result.knn_probes_path, {"probes": probes})
        _write_json(result.plan_rows_path, {"intents": plan})
        _write_json(
            result.manifest_path,
            _manifest(conn, world, seed, probes_count=len(probes), plan=plan),
        )
    finally:
        conn.close()
    return result


def _write_encrypted_world(world: World, db_path: Path) -> None:
    """Create the encrypted file, migrate it, and load the A5 world into it.

    Copying a :memory: world into an encrypted file fails in this SQLCipher build (backup
    gives "SQL logic error"), so the world is loaded in place. The steps mirror
    `eval.world_db.build_world_db`; its insert helpers are reused unchanged.
    """
    db_path.unlink(missing_ok=True)
    conn = open_encrypted(db_path, TEST_KEY_HEX)
    try:
        migrate(conn, SQL_DIR / "schema")
        _load_world(conn, world, ARMS["A5"].populate)
        conn.commit()
    finally:
        conn.close()


def _load_world(conn: sqlcipher3.Connection, world: World, populate: Populate) -> None:
    _insert_photos(conn, world, populate)
    if populate.faces:
        _insert_persons(conn, world)
    if populate.ocr:
        _insert_ocr(conn, world)
    if populate.places:
        _insert_places(conn, world)
    if populate.episodes:
        resegment(conn, SegmenterConfig(), NOW_TEXT)
        rebuild_places(conn, NOW_TEXT)
    if populate.facts:
        _insert_self(conn, world)
        derive_episode_facts(conn, now=NOW)


def _knn_probes(conn: sqlcipher3.Connection, world: World, seed: int) -> list[dict[str, Any]]:
    # The eval loader pads and normalises the 8-d vectors with this function, as the DB holds them.
    rng = np.random.default_rng(seed)
    photos = sorted(world.photos, key=lambda photo: photo.content_id)
    chosen = rng.choice(len(photos), size=PROBE_COUNT, replace=False)
    candidates = {photo.content_id for photo in photos}
    probes: list[dict[str, Any]] = []
    for number, index in enumerate(sorted(int(i) for i in chosen)):
        photo = photos[index]
        vector = np.frombuffer(_padded_unit(photo.image_vector), dtype=np.float32)
        neighbours = _knn_ranking(conn, "img", vector, SearchFilters(), candidates, NEIGHBOURS)
        probes.append(
            {
                "id": number,
                "query_content_id": photo.content_id,
                "vector": vector.tolist(),
                "expected_content_ids": neighbours,
            }
        )
    return probes


def _plan_rows(conn: sqlcipher3.Connection, world: World) -> dict[str, Any]:
    gazetteer = build_gazetteer(conn)
    place_ids = sorted(gazetteer.places.values())
    intents: dict[str, Any] = {}
    for name, runner in RUNNERS.items():
        cases: list[dict[str, Any]] = []
        for number in range(PLAN_CASES):
            slots = _case_slots(world, place_ids, number)
            result = runner(conn, slots)
            cases.append({"params": _params(slots), "rows": result.rows})
        intents[name] = {"sql": f"queries/{name}.sql", "cases": cases}
    return intents


def _case_slots(world: World, place_ids: list[int], number: int) -> Slots:
    """Case k: persona k, alternating place and time window, so each case is a real filter."""
    persona = world.personas[number % len(world.personas)]
    person = Slot("person", person_index(world, persona), persona, 100.0)
    place = (
        (Slot("place", place_ids[number % len(place_ids)], "place", 100.0),)
        if number % 2 == 0 and place_ids
        else ()
    )
    time = None
    if number % 3 == 0:
        episode = world.episodes[number * len(world.episodes) // PLAN_CASES]
        time = TimeRange(
            start=episode.start_utc,
            end=episode.start_utc + timedelta(days=PLAN_WINDOW_DAYS),
        )
    return Slots(people=(person,), places=place, time=time)


def _manifest(
    conn: sqlcipher3.Connection,
    world: World,
    seed: int,
    *,
    probes_count: int,
    plan: dict[str, Any],
) -> dict[str, Any]:
    counts = {table: _row_count(conn, table) for table in ROW_COUNT_TABLES}
    return {
        "seed": seed,
        "note": NOTE,
        "test_key_hex": TEST_KEY_HEX,
        "world_photos": len(world.photos),
        "world_personas": len(world.personas),
        "schema_migrations": len(load_migrations(SQL_DIR / "schema")),
        "row_counts": counts,
        "knn_probe_count": probes_count,
        "plan_case_count": sum(len(i["cases"]) for i in plan.values()),
    }


def _row_count(conn: sqlcipher3.Connection, table: str) -> int:
    # The table names are the fixed ROW_COUNT_TABLES constants, never user input.
    row = conn.execute(f"select count(*) from {table}").fetchone()
    return int(row[0])


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export mobile test fixtures (synthetic).")
    parser.add_argument("--out", type=Path, default=_REPO_ROOT / "mobile" / "fixtures")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    result = export(args.out, seed=args.seed)
    sys.stdout.write(f"exported to {result.db_path.parent}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
