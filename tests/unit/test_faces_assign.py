import json
from pathlib import Path

import numpy as np
import pytest
import sqlcipher3
from conftest import FakeKeyStore
from numpy.typing import NDArray
from tests.unit.test_fts import connect_memory

from pixelpal.db.init import init_database
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.memory.corrections import apply_correction_conn
from pixelpal.memory.faces_assign import assign_faces, assign_new_faces

NOW = "2026-12-13T12:00:00Z"
DIM = 128
MAX_DIST = 0.637  # 1 - 0.363, the config start value


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def vec(main: int, side: int | None = None, tilt: float = 0.0) -> NDArray[np.float32]:
    """A unit vector near axis `main`. `tilt` pulls it toward axis `side`."""
    v = np.zeros(DIM, dtype=np.float32)
    v[main] = 1.0
    if side is not None:
        v[side] = tilt
    return (v / np.linalg.norm(v)).astype(np.float32)


def add_face(
    conn: sqlcipher3.Connection, name: str, vector: NDArray[np.float32], *, clustered: int = 1
) -> tuple[str, int]:
    conn.execute(
        "insert or ignore into photos (content_hash, recorded_at) values (?, ?)", (name, NOW)
    )
    conn.execute(
        "insert into faces (content_hash, face_index, bbox_x, bbox_y, bbox_w, bbox_h, yunet_score,"
        " size_px, quality, clustered, crop_jpeg, recorded_at, model_id)"
        " values (?, 0, 0, 0, 80, 80, 0.9, 80, 0.9, ?, x'00', ?, 'fake')",
        (name, clustered, NOW),
    )
    conn.execute(
        "insert into vec_face_sface (face_key, clustered, embedding) values (?, ?, ?)",
        (f"{name}:0", clustered, vector.tobytes()),
    )
    return (name, 0)


def add_person(
    conn: sqlcipher3.Connection, members: list[tuple[str, int]], *, source: str = "model"
) -> int:
    """A visible person whose faces are `members`; every member is an exemplar."""
    cursor = conn.execute(
        "insert into persons (visible, origin, recorded_at) values (1, 'model', ?)", (NOW,)
    )
    person_id = cursor.lastrowid
    assert person_id is not None
    for content_hash, face_index in members:
        conn.execute(
            "insert into face_assignments (content_hash, face_index, person_id, assign_source,"
            " assigned_at) values (?, ?, ?, ?, ?)",
            (content_hash, face_index, person_id, source, NOW),
        )
        conn.execute(
            "insert into person_exemplars (person_id, face_key, added_at) values (?, ?, ?)",
            (person_id, f"{content_hash}:{face_index}", NOW),
        )
    return person_id


def person_of(conn: sqlcipher3.Connection, face: tuple[str, int]) -> int | None:
    row = conn.execute(
        "select person_id from face_assignments where content_hash = ? and face_index = ?", face
    ).fetchone()
    return None if row is None else int(row[0])


def test_face_joins_person_of_nearest_exemplar(conn: sqlcipher3.Connection) -> None:
    anna = add_person(conn, [add_face(conn, "a1", vec(0)), add_face(conn, "a2", vec(0, 9, 0.1))])
    add_person(conn, [add_face(conn, "b1", vec(1)), add_face(conn, "b2", vec(1, 9, 0.1))])
    new = add_face(conn, "new", vec(0, 9, 0.2))

    assign_faces(conn, [new], max_dist=MAX_DIST, now=NOW)

    assert person_of(conn, new) == anna


def test_core_point_creates_hidden_person(conn: sqlcipher3.Connection) -> None:
    first = add_face(conn, "c1", vec(2))
    add_face(conn, "c2", vec(2, 9, 0.1))
    add_face(conn, "c3", vec(2, 9, 0.2))

    assign_faces(conn, [first], max_dist=MAX_DIST, now=NOW)

    person_id = person_of(conn, first)
    assert person_id is not None
    row = conn.execute("select visible, origin from persons where id = ?", (person_id,)).fetchone()
    assert tuple(row) == (0, "model")


def test_non_core_face_is_deferred(conn: sqlcipher3.Connection) -> None:
    # Only one other face is close: the face plus one neighbour is below min_faces (3).
    lonely = add_face(conn, "d1", vec(3))
    add_face(conn, "d2", vec(3, 9, 0.1))
    add_face(conn, "far", vec(4))

    results = assign_faces(conn, [lonely], max_dist=MAX_DIST, now=NOW)

    assert results[0].outcome == "deferred"
    assert person_of(conn, lonely) is None
    assert conn.execute("select count(*) from persons").fetchone()[0] == 0


def add_not_this_person(conn: sqlcipher3.Connection, face: tuple[str, int], person_id: int) -> None:
    conn.execute(
        "insert into corrections (op, content_hash, face_index, payload, created_at)"
        " values ('not_this_person', ?, ?, ?, ?)",
        (*face, json.dumps({"person_id": person_id}), NOW),
    )


def test_not_this_person_pair_is_skipped(conn: sqlcipher3.Connection) -> None:
    anna = add_person(conn, [add_face(conn, "a1", vec(0)), add_face(conn, "a2", vec(0, 9, 0.1))])
    new = add_face(conn, "new", vec(0, 9, 0.2))
    add_not_this_person(conn, new, anna)

    assign_faces(conn, [new], max_dist=MAX_DIST, now=NOW)

    assert person_of(conn, new) != anna


def test_not_this_person_follows_merge_when_excluded_person_is_merged(
    conn: sqlcipher3.Connection,
) -> None:
    anna = add_person(conn, [add_face(conn, "a1", vec(0)), add_face(conn, "a2", vec(0, 9, 0.1))])
    bob = add_person(conn, [add_face(conn, "b1", vec(1)), add_face(conn, "b2", vec(1, 9, 0.1))])
    new = add_face(conn, "new", vec(0, 9, 0.2))
    add_not_this_person(conn, new, anna)
    apply_correction_conn(conn, "merge_person", now=NOW, source=anna, target=bob)

    assign_faces(conn, [new], max_dist=MAX_DIST, now=NOW)

    assert person_of(conn, new) != bob


def test_not_this_person_follows_merge_when_excluded_person_is_target(
    conn: sqlcipher3.Connection,
) -> None:
    anna = add_person(conn, [add_face(conn, "a1", vec(0)), add_face(conn, "a2", vec(0, 9, 0.1))])
    bob = add_person(conn, [add_face(conn, "b1", vec(1)), add_face(conn, "b2", vec(1, 9, 0.1))])
    new = add_face(conn, "new", vec(0, 9, 0.2))
    add_not_this_person(conn, new, bob)
    apply_correction_conn(conn, "merge_person", now=NOW, source=bob, target=anna)

    assign_faces(conn, [new], max_dist=MAX_DIST, now=NOW)

    assert person_of(conn, new) != anna


def test_hidden_person_becomes_visible_when_it_holds_three_faces(
    conn: sqlcipher3.Connection,
) -> None:
    faces = [
        add_face(conn, "v1", vec(5)),
        add_face(conn, "v2", vec(5, 9, 0.1)),
        add_face(conn, "v3", vec(5, 9, 0.2)),
    ]

    assign_faces(conn, faces[:2], max_dist=MAX_DIST, now=NOW)
    person_id = person_of(conn, faces[0])
    assert person_id is not None and person_of(conn, faces[1]) == person_id
    hidden = conn.execute("select visible from persons where id = ?", (person_id,)).fetchone()
    assert hidden[0] == 0

    assign_faces(conn, faces[2:], max_dist=MAX_DIST, now=NOW)

    shown = conn.execute("select visible from persons where id = ?", (person_id,)).fetchone()
    assert shown[0] == 1


def test_user_assigned_face_is_not_moved(conn: sqlcipher3.Connection) -> None:
    anna = add_person(conn, [add_face(conn, "a1", vec(0)), add_face(conn, "a2", vec(0, 9, 0.1))])
    bob = add_person(conn, [add_face(conn, "b1", vec(1)), add_face(conn, "b2", vec(1, 9, 0.1))])
    pinned = add_face(conn, "pin", vec(0, 9, 0.2))
    conn.execute(
        "insert into face_assignments (content_hash, face_index, person_id, assign_source,"
        " assigned_at) values (?, ?, ?, 'user', ?)",
        (*pinned, bob, NOW),
    )

    results = assign_faces(conn, [pinned], max_dist=MAX_DIST, now=NOW)

    assert results[0].outcome == "skipped"
    assert person_of(conn, pinned) == bob != anna


def test_low_margin_assignment_is_flagged_for_review(conn: sqlcipher3.Connection) -> None:
    # Two persons whose exemplars are about equally close to the new face.
    add_person(conn, [add_face(conn, "a1", vec(0, 2, 0.5)), add_face(conn, "a2", vec(0, 2, 0.5))])
    add_person(conn, [add_face(conn, "b1", vec(1, 2, 0.5)), add_face(conn, "b2", vec(1, 2, 0.5))])
    new = add_face(conn, "new", vec(2))
    clear = add_face(conn, "clear", vec(0, 2, 0.45))

    results = assign_faces(conn, [new, clear], max_dist=MAX_DIST, now=NOW, margin_min=0.05)

    ambiguous = results[0]
    assert ambiguous.outcome == "joined" and ambiguous.needs_review
    flagged = conn.execute(
        "select needs_review from face_assignments where content_hash = 'new'"
    ).fetchone()
    assert flagged[0] == 1
    assert not results[1].needs_review


def test_assign_new_faces_writes_through_the_writer(tmp_path: Path) -> None:
    db_path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    with Writer(db_path, store.key) as writer:
        faces = writer.submit(
            lambda c: [
                add_face(c, "w1", vec(6)),
                add_face(c, "w2", vec(6, 9, 0.1)),
                add_face(c, "w3", vec(6, 9, 0.2)),
            ]
        ).result()

        results = assign_new_faces(writer, faces, max_dist=MAX_DIST)

        assert [r.outcome for r in results] == ["created", "joined", "joined"]
        visible = writer.submit(lambda c: c.execute("select visible from persons").fetchall())
        assert [tuple(r) for r in visible.result()] == [(1,)]
