import json

import pytest
import sqlcipher3
from tests.unit.test_faces_assign import NOW, add_face, add_person, vec
from tests.unit.test_faces_assign import PARAMS as ASSIGN
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.consolidate import ConsolidateParams, consolidate_connection
from pixelpal.memory.corrections import apply_correction_conn

PARAMS = ConsolidateParams(assign=ASSIGN, merge_dist=0.5)


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def exemplar_keys(conn: sqlcipher3.Connection, person_id: int) -> set[str]:
    rows = conn.execute(
        "select face_key from person_exemplars where person_id = ?", (person_id,)
    ).fetchall()
    return {r[0] for r in rows}


def test_exemplars_are_diverse_when_refreshed(conn: sqlcipher3.Connection) -> None:
    # 30 faces in 3 tight groups (axes 0, 1, 2 with tiny noise): 20 exemplars must cover all 3.
    members = []
    for group in range(3):
        for i in range(10):
            members.append(add_face(conn, f"g{group}f{i}", vec(group, 9 + i, 0.01)))
    person = add_person(conn, members[:1])
    for content_hash, index in members[1:]:
        conn.execute(
            "insert into face_assignments (content_hash, face_index, person_id, assign_source,"
            " assigned_at) values (?, ?, ?, 'model', ?)",
            (content_hash, index, person, NOW),
        )

    consolidate_connection(conn, PARAMS, NOW)

    keys = exemplar_keys(conn, person)
    assert len(keys) == 20
    assert {k[:2] for k in keys} == {"g0", "g1", "g2"}


def items(conn: sqlcipher3.Connection, kind: str) -> list[dict[str, object]]:
    rows = conn.execute("select payload from review_items where kind = ?", (kind,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def two_close_persons(conn: sqlcipher3.Connection) -> tuple[int, int]:
    """Anna and Ben: exemplars about 0.995 cosine apart. Cara is far from both."""
    anna = add_person(conn, [add_face(conn, f"a{i}", vec(0, 9, 0.01 * i)) for i in range(3)])
    ben = add_person(conn, [add_face(conn, f"b{i}", vec(0, 8, 0.1 + 0.01 * i)) for i in range(3)])
    add_person(conn, [add_face(conn, f"c{i}", vec(1, 7, 0.01 * i)) for i in range(3)])
    return anna, ben


def test_merge_is_proposed_not_applied(conn: sqlcipher3.Connection) -> None:
    anna, ben = two_close_persons(conn)

    report = consolidate_connection(conn, PARAMS, NOW)

    assert report.merges_proposed == 1
    assert items(conn, "merge") == [{"person_a": anna, "person_b": ben}]
    assert (
        conn.execute("select count(*) from persons where merged_into is not null").fetchone()[0]
        == 0
    )


def count_items(conn: sqlcipher3.Connection) -> int:
    return int(conn.execute("select count(*) from review_items").fetchone()[0])


def test_second_consolidate_adds_no_items_when_nothing_changed(
    conn: sqlcipher3.Connection,
) -> None:
    two_close_persons(conn)
    consolidate_connection(conn, PARAMS, NOW)
    first = count_items(conn)

    again = consolidate_connection(conn, PARAMS, NOW)

    assert first > 0
    assert count_items(conn) == first
    assert (again.merges_proposed, again.low_margin_queued, again.self_proposed) == (0, 0, 0)


def test_low_margin_face_becomes_review_item(conn: sqlcipher3.Connection) -> None:
    person = add_person(conn, [add_face(conn, f"a{i}", vec(0, 9, 0.01 * i)) for i in range(3)])
    conn.execute(
        "update face_assignments set needs_review = 1, assign_conf = 0.02 where content_hash = 'a1'"
    )

    report = consolidate_connection(conn, PARAMS, NOW)

    assert report.low_margin_queued == 1
    assert items(conn, "low_margin") == [
        {"content_hash": "a1", "face_index": 0, "person_id": person, "margin": 0.02}
    ]


def test_self_is_proposed_once_for_the_largest_person(conn: sqlcipher3.Connection) -> None:
    add_person(conn, [add_face(conn, f"a{i}", vec(0, 9, 0.01 * i)) for i in range(3)])
    big = add_person(conn, [add_face(conn, f"b{i}", vec(1, 9, 0.01 * i)) for i in range(5)])

    consolidate_connection(conn, PARAMS, NOW)
    consolidate_connection(conn, PARAMS, NOW)

    assert items(conn, "self") == [{"person_id": big, "faces": 5}]


def test_person_is_not_self_until_confirm_self_when_self_is_proposed(
    conn: sqlcipher3.Connection,
) -> None:
    big = add_person(conn, [add_face(conn, f"s{n}", vec(0, 9, 0.05 * n)) for n in range(5)])

    consolidate_connection(conn, PARAMS, NOW)

    assert items(conn, "self") == [{"person_id": big, "faces": 5}]
    assert conn.execute("select is_self from persons where id = ?", (big,)).fetchone()[0] == 0
    apply_correction_conn(conn, "confirm_self", now=NOW, person_id=big)
    assert conn.execute("select is_self from persons where id = ?", (big,)).fetchone()[0] == 1


def test_self_is_not_proposed_when_confirm_self_exists(conn: sqlcipher3.Connection) -> None:
    person = add_person(conn, [add_face(conn, f"a{i}", vec(0, 9, 0.01 * i)) for i in range(3)])
    conn.execute(
        "insert into corrections (op, payload, created_at) values ('confirm_self', ?, ?)",
        (json.dumps({"person_id": person}), NOW),
    )

    report = consolidate_connection(conn, PARAMS, NOW)

    assert report.self_proposed == 0
    assert items(conn, "self") == []


def test_deferred_faces_are_retried_when_consolidating(conn: sqlcipher3.Connection) -> None:
    for i in range(3):
        add_face(conn, f"n{i}", vec(2, 9, 0.01 * i))  # three free close faces: a core point

    report = consolidate_connection(conn, PARAMS, NOW)

    assert report.assigned == 3
    assert conn.execute("select count(*) from face_assignments").fetchone()[0] == 3


def test_consolidate_skips_visible_person_with_no_exemplars_when_proposing_merges(
    conn: sqlcipher3.Connection,
) -> None:
    conn.execute(
        "insert into persons (origin, visible, recorded_at) values ('user', 1, ?)", (NOW,)
    )  # the owner made this person; it has no face yet, so no exemplar

    report = consolidate_connection(conn, PARAMS, NOW)

    assert report.merges_proposed == 0
