"""Undo of a correction is a new inverse row, never a delete (ADR 0013; spec 08 ticket 8.5)."""

import pytest
import sqlcipher3
from tests.unit.test_corrections import cluster_two_people
from tests.unit.test_faces_assign import NOW, person_of
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.corrections import apply_correction_conn, replay_conn
from pixelpal.memory.undo import UndoError, undo_conn


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def name_of(conn: sqlcipher3.Connection, person: int) -> str | None:
    row = conn.execute("select display_name from persons where id = ?", (person,)).fetchone()
    return None if row is None else row[0]


def test_undo_restores_name_when_rename_logged(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="Anna")
    second = apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="Ann")

    undo_conn(conn, second, now=NOW)

    assert name_of(conn, ann) == "Anna"


def test_undo_drops_alias_when_add_alias_logged(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    added = apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")

    undo_conn(conn, added, now=NOW)

    assert conn.execute("select count(*) from person_aliases").fetchone()[0] == 0


def test_undo_unassigns_face_when_assign_logged(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    bob = person_of(conn, b[0])
    assigned = apply_correction_conn(conn, "assign_face", now=NOW, face=a[2], person_id=bob)

    undo_conn(conn, assigned, now=NOW)

    assert person_of(conn, a[2]) is None


def test_undo_lifts_block_when_not_this_person_logged(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    apply_correction_conn(conn, "assign_face", now=NOW, face=a[0], person_id=ann)
    blocked = apply_correction_conn(conn, "not_this_person", now=NOW, face=a[4], person_id=ann)

    sql = (SQL_DIR / "internal/select_excluded_persons.sql").read_text(encoding="utf-8")
    assert conn.execute(sql, a[4]).fetchall() == [(ann,)]

    undo_conn(conn, blocked, now=NOW)

    assert conn.execute(sql, a[4]).fetchall() == []


def test_undo_clears_place_when_set_place_logged(conn: sqlcipher3.Connection) -> None:
    conn.execute(
        "insert into photos (content_hash, taken_at_utc, time_source, time_confidence,"
        " recorded_at) values ('p1', '2026-01-01T00:00:00Z', 'exif', 1.0, ?)",
        (NOW,),
    )
    placed = apply_correction_conn(conn, "set_place", now=NOW, content_hash="p1", name="Cafe Z")

    undo_conn(conn, placed, now=NOW)

    ops = [r[0] for r in conn.execute("select op from corrections order by id")]
    assert ops[-1] == "clear_place"


def test_undo_survives_replay_when_corrections_rerun(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    first = apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")
    undo_conn(conn, first, now=NOW)
    conn.execute("delete from person_aliases")

    replay_conn(conn, now=NOW)

    assert conn.execute("select count(*) from person_aliases").fetchone()[0] == 0


def test_undo_refused_when_op_is_merge(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    merged = apply_correction_conn(
        conn, "merge_person", now=NOW, source=person_of(conn, a[0]), target=person_of(conn, b[0])
    )

    with pytest.raises(UndoError, match="split"):
        undo_conn(conn, merged, now=NOW)


def test_undo_refused_when_correction_is_unknown(conn: sqlcipher3.Connection) -> None:
    with pytest.raises(UndoError, match="does not exist"):
        undo_conn(conn, 999, now=NOW)


def test_undo_refused_when_newer_rename_exists(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    first = apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="B")
    apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="C")

    with pytest.raises(UndoError, match="newer"):
        undo_conn(conn, first, now=NOW)

    assert name_of(conn, ann) == "C"


def test_undo_refused_when_already_undone(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    added = apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")
    undo_conn(conn, added, now=NOW)
    apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")

    with pytest.raises(UndoError, match="newer"):
        undo_conn(conn, added, now=NOW)

    assert conn.execute("select count(*) from person_aliases").fetchone()[0] == 1


def test_undo_refused_when_face_was_assigned_again(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    first = apply_correction_conn(conn, "assign_face", now=NOW, face=a[2], person_id=bob)
    apply_correction_conn(conn, "assign_face", now=NOW, face=a[2], person_id=ann)

    with pytest.raises(UndoError, match="newer"):
        undo_conn(conn, first, now=NOW)

    assert person_of(conn, a[2]) == ann


def test_undo_refused_when_person_was_merged(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    renamed = apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="Anna")
    apply_correction_conn(conn, "merge_person", now=NOW, source=ann, target=bob)

    with pytest.raises(UndoError, match="merged"):
        undo_conn(conn, renamed, now=NOW)
