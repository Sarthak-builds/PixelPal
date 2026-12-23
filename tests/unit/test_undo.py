"""Undo of a correction is a new inverse row, never a delete (ADR 0013; spec 08 ticket 8.5)."""

import json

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


def photo_with_place(conn: sqlcipher3.Connection, content_hash: str) -> None:
    conn.execute(
        "insert into photos (content_hash, taken_at_utc, time_source, time_confidence,"
        " recorded_at) values (?, '2026-01-01T00:00:00Z', 'exif', 1.0, ?)",
        (content_hash, NOW),
    )


def place_name_of(conn: sqlcipher3.Connection, content_hash: str) -> str | None:
    row = conn.execute(
        "select p.name from photo_places pp join places p on p.id = pp.place_id"
        " where pp.content_hash = ? and pp.source = 'user'",
        (content_hash,),
    ).fetchone()
    return None if row is None else row[0]


def test_undo_restores_first_place_when_set_place_twice(conn: sqlcipher3.Connection) -> None:
    photo_with_place(conn, "p1")
    apply_correction_conn(conn, "set_place", now=NOW, content_hash="p1", name="Cafe Z")
    second = apply_correction_conn(conn, "set_place", now=NOW, content_hash="p1", name="Park Y")

    undo_conn(conn, second, now=NOW)

    assert place_name_of(conn, "p1") == "Cafe Z"


def test_undo_survives_replay_when_place_restored(conn: sqlcipher3.Connection) -> None:
    photo_with_place(conn, "p1")
    apply_correction_conn(conn, "set_place", now=NOW, content_hash="p1", name="Cafe Z")
    second = apply_correction_conn(conn, "set_place", now=NOW, content_hash="p1", name="Park Y")
    undo_conn(conn, second, now=NOW)
    conn.execute("delete from photo_places")

    replay_conn(conn, now=NOW)

    assert place_name_of(conn, "p1") == "Cafe Z"


def test_undo_restores_first_person_when_face_assigned_twice(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    apply_correction_conn(conn, "assign_face", now=NOW, face=a[2], person_id=bob)
    second = apply_correction_conn(conn, "assign_face", now=NOW, face=a[2], person_id=ann)

    undo_conn(conn, second, now=NOW)

    assert person_of(conn, a[2]) == bob


def test_undo_refused_when_person_was_merged_and_op_is_assign(
    conn: sqlcipher3.Connection,
) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    assigned = apply_correction_conn(conn, "assign_face", now=NOW, face=a[2], person_id=ann)
    apply_correction_conn(conn, "merge_person", now=NOW, source=ann, target=bob)

    with pytest.raises(UndoError, match="merged"):
        undo_conn(conn, assigned, now=NOW)


def test_undo_refused_when_person_was_merged_and_op_is_not_this_person(
    conn: sqlcipher3.Connection,
) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    blocked = apply_correction_conn(conn, "not_this_person", now=NOW, face=a[4], person_id=ann)
    apply_correction_conn(conn, "merge_person", now=NOW, source=ann, target=bob)

    with pytest.raises(UndoError, match="merged"):
        undo_conn(conn, blocked, now=NOW)


def test_undo_refused_when_face_was_moved_by_split(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    assigned = apply_correction_conn(conn, "assign_face", now=NOW, face=a[3], person_id=ann)
    apply_correction_conn(conn, "split_person", now=NOW, faces=[a[2], a[3]])

    with pytest.raises(UndoError, match="moved"):
        undo_conn(conn, assigned, now=NOW)


@pytest.mark.parametrize("op", ["add_alias", "rename", "assign_face", "not_this_person"])
def test_undo_refused_when_row_is_an_undo(conn: sqlcipher3.Connection, op: str) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    args = {
        "add_alias": {"person_id": ann, "alias": "Annie"},
        "rename": {"person_id": ann, "display_name": "Anna"},
        "assign_face": {"face": a[2], "person_id": bob},
        "not_this_person": {"face": a[4], "person_id": ann},
    }[op]
    original = apply_correction_conn(conn, op, now=NOW, **args)
    undone = undo_conn(conn, original, now=NOW)

    with pytest.raises(UndoError, match="itself an undo"):
        undo_conn(conn, undone, now=NOW)


def test_undo_refused_when_row_is_an_undo_of_set_place(conn: sqlcipher3.Connection) -> None:
    photo_with_place(conn, "p1")
    placed = apply_correction_conn(conn, "set_place", now=NOW, content_hash="p1", name="Cafe Z")
    undone = undo_conn(conn, placed, now=NOW)

    with pytest.raises(UndoError, match="itself an undo"):
        undo_conn(conn, undone, now=NOW)


def test_undo_refused_when_rename_row_has_no_previous(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="Anna")
    old = conn.execute(
        "insert into corrections (op, payload, created_at) values ('rename', ?, ?)",
        (f'{{"person_id": {ann}, "display_name": "Anne"}}', NOW),
    ).lastrowid
    assert old is not None
    conn.execute("update persons set display_name = 'Anne' where id = ?", (ann,))

    with pytest.raises(UndoError, match="too old"):
        undo_conn(conn, old, now=NOW)

    assert name_of(conn, ann) == "Anne"


def test_rename_keeps_own_name_as_previous_when_person_was_merged(
    conn: sqlcipher3.Connection,
) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    apply_correction_conn(conn, "rename", now=NOW, person_id=bob, display_name="Bob")
    apply_correction_conn(conn, "merge_person", now=NOW, source=ann, target=bob)

    renamed = apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="X")

    row = conn.execute("select payload from corrections where id = ?", (renamed,)).fetchone()
    assert json.loads(row[0])["previous"] is None


def test_undo_restores_unnamed_when_first_rename_of_unnamed_person(
    conn: sqlcipher3.Connection,
) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    assert name_of(conn, ann) is None
    renamed = apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="Anna")

    undone = undo_conn(conn, renamed, now=NOW)

    assert name_of(conn, ann) is None
    row = conn.execute("select op from corrections where id = ?", (undone,)).fetchone()
    assert row[0] == "clear_name"


def test_undo_to_unnamed_survives_replay_when_corrections_rerun(
    conn: sqlcipher3.Connection,
) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    renamed = apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="Anna")
    undo_conn(conn, renamed, now=NOW)
    conn.execute("update persons set display_name = 'stale' where id = ?", (ann,))

    replay_conn(conn, now=NOW)

    assert name_of(conn, ann) is None


def test_undo_refused_when_clear_name_row_is_undone(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    renamed = apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="Anna")
    undone = undo_conn(conn, renamed, now=NOW)

    with pytest.raises(UndoError, match="itself an undo"):
        undo_conn(conn, undone, now=NOW)


def alias_count(conn: sqlcipher3.Connection, person: int) -> int:
    sql = "select count(*) from person_aliases where person_id = ? and alias = 'Annie'"
    return int(conn.execute(sql, (person,)).fetchone()[0])


def test_undo_keeps_alias_when_older_row_already_added_it(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")
    again = apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")

    undo_conn(conn, again, now=NOW)

    assert alias_count(conn, ann) == 1


def test_undo_keeps_alias_after_replay_when_older_row_already_added_it(
    conn: sqlcipher3.Connection,
) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")
    again = apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")
    undo_conn(conn, again, now=NOW)
    conn.execute("delete from person_aliases")

    replay_conn(conn, now=NOW)

    assert alias_count(conn, ann) == 1
