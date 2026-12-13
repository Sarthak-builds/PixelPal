"""Load a synthetic world into an in-memory, migrated DB for the arm runs (ADR 0016, spec 09, 9.5).

Each layer is written only when its `Populate` flag is set, so an arm sees only what it needs.
Vectors are always written: every arm searches images. Derived steps (episodes, places, facts)
run the real code, as `facts_eval` does. No model runs here: the world's own 8-d vectors are
padded to the 768-d table. Names are the fixed names of `eval.generator.questions`.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import numpy as np
import sqlcipher3
import sqlite_vec

from eval.generator.questions import person_name, poi_name
from eval.generator.world import World, WorldPhoto
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.episodes import SegmenterConfig
from pixelpal.memory.episodes_persist import resegment
from pixelpal.memory.facts_episodes import derive_episode_facts
from pixelpal.memory.places_rows import rebuild_places
from pixelpal.times import utc_text

VEC_DIM: Final = 768  # the image table's dimension (sql/schema/0004_vec_img.sql)
NOW: Final = datetime(2027, 1, 1, tzinfo=UTC)
NOW_TEXT: Final = utc_text(NOW)
NAME_SEARCH_LIMIT: Final = 100  # ids p_00..p_99 and poi_0..poi_99 are searched for a name


@dataclass(frozen=True)
class Populate:
    faces: bool = False
    places: bool = False
    ocr: bool = False
    episodes: bool = False
    facts: bool = False


def build_world_db(world: World, *, populate: Populate) -> sqlcipher3.Connection:
    if populate.facts and not populate.episodes:
        raise ValueError("facts need episodes")
    conn = sqlcipher3.connect(":memory:")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    migrate(conn, SQL_DIR / "schema")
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
    return conn


def person_index(world: World, persona: str) -> int:
    """The persons.id of a world persona (1-based; the owner row is never a persona)."""
    return world.personas.index(persona) + 1


def person_id_for_name(name: str) -> str | None:
    """The world persona id whose display name is `name` (the first match among p_00..)."""
    for number in range(NAME_SEARCH_LIMIT):
        persona = f"p_{number:02d}"
        if person_name(persona) == name:
            return persona
    return None


def poi_id_for_name(name: str) -> str | None:
    """The world POI id whose place name is `name` (the first match among poi_0..)."""
    for number in range(NAME_SEARCH_LIMIT):
        poi = f"poi_{number}"
        if poi_name(poi) == name:
            return poi
    return None


def _insert_photos(conn: sqlcipher3.Connection, world: World, populate: Populate) -> None:
    for photo in world.photos:
        gps = (photo.lat, photo.lon) if populate.places else (None, None)
        conn.execute(
            "insert into photos (content_hash, taken_at_utc, time_source, camera_make,"
            " gps_lat, gps_lon, recorded_at) values (?, ?, ?, ?, ?, ?, ?)",
            (
                photo.content_id,
                utc_text(photo.taken_at_utc),
                photo.time_source,
                "Acme" if photo.camera else None,
                *gps,
                NOW_TEXT,
            ),
        )
        conn.execute(
            "insert into vec_img_eg2_768 (content_hash, taken_year, embedding) values (?, ?, ?)",
            (photo.content_id, photo.taken_at_utc.year, _padded_unit(photo.image_vector)),
        )


def _padded_unit(values: tuple[float, ...]) -> bytes:
    """Zero-pad to the table's width, then unit-normalise (the table holds cosine vectors)."""
    padded = np.zeros(VEC_DIM, dtype=np.float32)
    padded[: len(values)] = values
    return (padded / np.linalg.norm(padded)).astype(np.float32).tobytes()


def _insert_persons(conn: sqlcipher3.Connection, world: World) -> None:
    for persona in world.personas:
        conn.execute(
            "insert into persons (id, display_name, visible, origin, recorded_at)"
            " values (?, ?, 1, 'model', ?)",
            (person_index(world, persona), person_name(persona), NOW_TEXT),
        )
    for photo in world.photos:
        for persona in photo.person_ids:
            index = person_index(world, persona)
            conn.execute(
                "insert into face_assignments (content_hash, face_index, person_id, assign_source,"
                " assigned_at) values (?, ?, ?, 'model', ?)",
                (photo.content_id, index, index, NOW_TEXT),
            )


def _insert_self(conn: sqlcipher3.Connection, world: World) -> None:
    """The owner takes the photos, so is in no photo (as facts_eval does)."""
    conn.execute(
        "insert into persons (id, origin, visible, is_self, recorded_at)"
        " values (?, 'user', 1, 1, ?)",
        (len(world.personas) + 1, NOW_TEXT),
    )


def _insert_ocr(conn: sqlcipher3.Connection, world: World) -> None:
    for photo in world.photos:
        if photo.ocr_text is None:
            continue
        conn.execute(
            "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
            " recorded_at) values (?, ?, 'en', 'world', 'synthetic', ?)",
            (photo.content_id, photo.ocr_text, NOW_TEXT),
        )
        if photo.doc_type is not None:
            _insert_document(conn, photo)


def _insert_document(conn: sqlcipher3.Connection, photo: WorldPhoto) -> None:
    """Masked number and a fake keyed-looking hash only; the world never holds a full number."""
    masked = photo.doc_masked_number or ""
    number_hmac = f"synthetic:{masked}"
    conn.execute(
        "insert into doc_detections (content_hash, doc_type, confidence, masked_number,"
        " number_hmac, signals, recorded_at) values (?, ?, 0.9, ?, ?, '[]', ?)",
        (photo.content_id, photo.doc_type, masked, number_hmac, NOW_TEXT),
    )
    conn.execute(
        "insert or ignore into documents (doc_type, number_hmac, masked_number, recorded_at)"
        " values (?, ?, ?, ?)",
        (photo.doc_type, number_hmac, masked, NOW_TEXT),
    )
    doc_id = conn.execute(
        "select id from documents where doc_type = ? and number_hmac = ?",
        (photo.doc_type, number_hmac),
    ).fetchone()[0]
    conn.execute(
        "insert or ignore into document_photos (document_id, content_hash) values (?, ?)",
        (doc_id, photo.content_id),
    )


def _insert_places(conn: sqlcipher3.Connection, world: World) -> None:
    """Named places for geotagged photos. Only the name and the POI key are written, as the
    `places` stage would; the coordinates stay on `photos`."""
    place_ids: dict[str, int] = {}
    for photo in world.photos:
        if photo.poi_id is None:
            continue
        if photo.poi_id not in place_ids:
            cursor = conn.execute(
                "insert into places (kind, poi_key, name, category, locality, trust_tier,"
                " created_at_utc) values ('poi', ?, ?, 'cafe', NULL, 'deterministic', ?)",
                (photo.poi_id, poi_name(photo.poi_id), NOW_TEXT),
            )
            place_ids[photo.poi_id] = int(cursor.lastrowid or 0)
        conn.execute(
            "insert into place_candidates (content_hash, rank, poi_key, name, category,"
            " distance_m, score) values (?, 1, ?, ?, 'cafe', 10.0, 0.9)",
            (photo.content_id, photo.poi_id, poi_name(photo.poi_id)),
        )
        conn.execute(
            "insert into photo_places (content_hash, poi_key, locality, score, place_id)"
            " values (?, ?, NULL, 0.9, ?)",
            (photo.content_id, photo.poi_id, place_ids[photo.poi_id]),
        )
