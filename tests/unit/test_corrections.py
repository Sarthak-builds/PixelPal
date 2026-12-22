import json

import pytest
import sqlcipher3
from tests.unit.test_faces_assign import NOW, PARAMS, add_face, person_of, vec
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.corrections import apply_correction_conn, recluster_conn, replay_conn
from pixelpal.memory.faces_assign import FaceId, assign_faces


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def cluster_two_people(conn: sqlcipher3.Connection) -> tuple[list[FaceId], list[FaceId]]:
    """Five faces near axis 0 and five near axis 1, assigned by the model."""
    a = [add_face(conn, f"a{n}", vec(0, 9, 0.05 * n)) for n in range(5)]
    b = [add_face(conn, f"b{n}", vec(1, 9, 0.05 * n)) for n in range(5)]
    assign_faces(conn, a + b, PARAMS, now=NOW)
    return a, b


def test_user_assignment_survives_recluster(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    bob = person_of(conn, b[0])
    assert bob is not None
    apply_correction_conn(conn, "assign_face", now=NOW, face=a[2], person_id=bob)

    recluster_conn(conn, model_id="face-v2", params=PARAMS, now=NOW)

    assert person_of(conn, a[2]) == bob
    source = conn.execute(
        "select assign_source from face_assignments where content_hash = 'a2'"
    ).fetchone()
    assert source[0] == "user"


def test_merge_leaves_tombstone(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    assert ann is not None and bob is not None
    before = conn.execute("select count(*) from persons").fetchone()[0]

    apply_correction_conn(conn, "merge_person", now=NOW, source=ann, target=bob)

    assert conn.execute("select count(*) from persons").fetchone()[0] == before
    assert conn.execute("select merged_into from persons where id = ?", (ann,)).fetchone()[0] == bob
    assert {person_of(conn, f) for f in a + b} == {bob}
    moved = conn.execute(
        "select assign_source from face_assignments where content_hash = 'a0'"
    ).fetchone()
    assert moved[0] == "user"


def test_replay_restores_corrections_in_order(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    assert ann is not None and bob is not None
    apply_correction_conn(conn, "assign_face", now=NOW, face=a[1], person_id=bob)
    apply_correction_conn(conn, "assign_face", now=NOW, face=a[1], person_id=ann)  # last one wins
    apply_correction_conn(conn, "assign_face", now=NOW, face=b[1], person_id=ann)
    conn.execute("delete from face_assignments")  # a fresh derivation with no owner rows
    conn.execute("delete from person_exemplars")

    replayed = replay_conn(conn, now=NOW)
    replay_conn(conn, now=NOW)  # idempotent: a second run changes nothing

    assert replayed == 3
    assert (person_of(conn, a[1]), person_of(conn, b[1])) == (ann, ann)
    assert conn.execute("select count(*) from corrections").fetchone()[0] == 3
    assert conn.execute("select count(*) from face_assignments").fetchone()[0] == 2


def test_split_assigns_selected_faces_to_new_person(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    chosen = [a[3], a[4]]

    apply_correction_conn(conn, "split_person", now=NOW, faces=chosen)

    new = person_of(conn, a[3])
    assert new is not None and new != ann and person_of(conn, a[4]) == new
    assert person_of(conn, a[0]) == ann
    origin = conn.execute("select origin, visible from persons where id = ?", (new,)).fetchone()
    assert tuple(origin) == ("user", 1)
    row = conn.execute("select content_hash, face_index from corrections").fetchone()
    assert tuple(row) == tuple(chosen[0])


def user_rows(conn: sqlcipher3.Connection) -> list[tuple[str, int, int]]:
    rows = conn.execute(
        "select content_hash, face_index, person_id from face_assignments"
        " where assign_source = 'user' order by content_hash, face_index"
    ).fetchall()
    return [tuple(r) for r in rows]


def test_merge_then_recluster_with_new_model_keeps_every_user_assignment(
    conn: sqlcipher3.Connection,
) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    assert ann is not None and bob is not None
    apply_correction_conn(conn, "assign_face", now=NOW, face=b[4], person_id=ann)
    apply_correction_conn(conn, "merge_person", now=NOW, source=ann, target=bob)
    before = user_rows(conn)

    recluster_conn(conn, model_id="face-v2", params=PARAMS, now=NOW)

    assert user_rows(conn) == before
    assert {person_of(conn, f) for f in a + b} == {bob}
    assert conn.execute("select merged_into from persons where id = ?", (ann,)).fetchone()[0] == bob
    assert conn.execute("select distinct model_id from faces").fetchall()[0][0] == "face-v2"


def test_correction_points_to_content_hash_and_face_index(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    bob = person_of(conn, b[0])

    apply_correction_conn(conn, "assign_face", now=NOW, face=a[1], person_id=bob)

    row = conn.execute("select op, content_hash, face_index, payload from corrections").fetchone()
    assert (row[0], row[1], row[2]) == ("assign_face", "a1", 0)
    assert json.loads(row[3]) == {"person_id": bob, "previous_person_id": None}


def test_corrections_cannot_be_updated_or_deleted(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    apply_correction_conn(conn, "assign_face", now=NOW, face=a[1], person_id=person_of(conn, b[0]))

    with pytest.raises(sqlcipher3.Error, match="append-only"):
        conn.execute("update corrections set op = 'x'")
    with pytest.raises(sqlcipher3.Error, match="append-only"):
        conn.execute("delete from corrections")


def test_confirm_self_is_stored_and_replayed(conn: sqlcipher3.Connection) -> None:
    a, b = cluster_two_people(conn)
    ann, bob = person_of(conn, a[0]), person_of(conn, b[0])
    apply_correction_conn(conn, "confirm_self", now=NOW, person_id=ann)
    apply_correction_conn(conn, "confirm_self", now=NOW, person_id=bob)  # the owner changed mind
    conn.execute("update persons set is_self = 0")  # a fresh derivation

    replay_conn(conn, now=NOW)

    selfs = conn.execute("select id from persons where is_self = 1").fetchall()
    assert [r[0] for r in selfs] == [bob]
    assert (
        conn.execute("select count(*) from corrections where op = 'confirm_self'").fetchone()[0]
        == 2
    )


def test_not_this_person_pair_is_never_assigned_after_recluster(
    conn: sqlcipher3.Connection,
) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    apply_correction_conn(conn, "assign_face", now=NOW, face=a[0], person_id=ann)  # keeps Ann alive
    apply_correction_conn(conn, "not_this_person", now=NOW, face=a[4], person_id=ann)

    assert person_of(conn, a[4]) is None  # the link is cut at once

    recluster_conn(conn, model_id="face-v2", params=PARAMS, now=NOW)

    assert person_of(conn, a[4]) != ann


def test_rename_and_alias_are_stored_and_replayed(conn: sqlcipher3.Connection) -> None:
    a, _ = cluster_two_people(conn)
    ann = person_of(conn, a[0])
    apply_correction_conn(conn, "rename", now=NOW, person_id=ann, display_name="Anna")
    apply_correction_conn(conn, "add_alias", now=NOW, person_id=ann, alias="Annie")
    conn.execute("update persons set display_name = null")
    conn.execute("delete from person_aliases")

    replay_conn(conn, now=NOW)

    assert (
        conn.execute("select display_name from persons where id = ?", (ann,)).fetchone()[0]
        == "Anna"
    )
    assert conn.execute("select alias from person_aliases").fetchall()[0][0] == "Annie"
