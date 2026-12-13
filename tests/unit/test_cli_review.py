import json
from pathlib import Path

import numpy as np
import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from eval.generator.faces import generate_faces
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted

NOW = "2026-12-13T12:00:00Z"


class Db:
    """The test database: init through the CLI, then plain SQL for the setup."""

    def __init__(self, tmp_path: Path, key_store: FakeKeyStore) -> None:
        self.path = tmp_path / "data" / "pixelpal.db"
        self.key_store = key_store
        self.runner = CliRunner()
        self.app: typer.Typer = make_app(lambda: key_store)
        assert self.runner.invoke(self.app, ["init"]).exit_code == 0

    def connect(self) -> sqlcipher3.Connection:
        assert self.key_store.key is not None
        return open_encrypted(self.path, self.key_store.key)

    def invoke(self, *args: str, input: str | None = None) -> tuple[int, str]:
        result = self.runner.invoke(self.app, list(args), input=input)
        return result.exit_code, result.output

    def add_person(
        self,
        identity: int,
        faces: int = 3,
        *,
        name: str | None = None,
        visible: int = 1,
        tag: str = "",
    ) -> list[tuple[str, int]]:
        """One person with `faces` synthetic faces of one identity. Returns the face keys."""
        conn = self.connect()
        try:
            hashes = [f"{tag}{identity:02d}{n:02d}".ljust(64, "0") for n in range(faces)]
            made = [f for f in generate_faces(identity + 1, hashes, 1) if f.face_index == 0]
            person = conn.execute(
                "insert into persons (display_name, visible, origin, recorded_at)"
                " values (?, ?, 'model', ?)",
                (name, visible, NOW),
            ).lastrowid
            keys = []
            for face in made:
                conn.execute(
                    "insert or ignore into photos (content_hash, recorded_at) values (?, ?)",
                    (face.content_hash, NOW),
                )
                conn.execute(
                    "insert into faces (content_hash, face_index, bbox_x, bbox_y, bbox_w, bbox_h,"
                    " yunet_score, size_px, quality, clustered, crop_jpeg, recorded_at, model_id)"
                    " values (?, ?, 0, 0, 80, 80, 0.9, 80, 0.9, 1, x'00', ?, 'fake')",
                    (face.content_hash, face.face_index, NOW),
                )
                key = f"{face.content_hash}:{face.face_index}"
                conn.execute(
                    "insert into vec_face_sface (face_key, clustered, embedding) values (?, 1, ?)",
                    (key, face.vector.astype(np.float32).tobytes()),
                )
                conn.execute(
                    "insert into face_assignments (content_hash, face_index, person_id,"
                    " assign_source, assigned_at) values (?, ?, ?, 'model', ?)",
                    (face.content_hash, face.face_index, person, NOW),
                )
                keys.append((face.content_hash, face.face_index))
            conn.commit()
            return keys
        finally:
            conn.close()

    def rows(self, sql: str) -> list[tuple[object, ...]]:
        conn = self.connect()
        try:
            return [tuple(r) for r in conn.execute(sql).fetchall()]
        finally:
            conn.close()


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore) -> Db:
    monkeypatch.setenv("PP_DB_PATH", str(tmp_path / "data" / "pixelpal.db"))
    return Db(tmp_path, key_store)


def make_low_margin(db: Db) -> tuple[str, int]:
    """Two people; one face of the first is marked low-margin by the assigner."""
    face = db.add_person(0)[0]
    db.add_person(1)
    conn = db.connect()
    conn.execute(
        "update face_assignments set needs_review = 1, assign_conf = 0.02"
        " where content_hash = ? and face_index = ?",
        face,
    )
    conn.commit()
    conn.close()
    return face


def open_kinds(db: Db) -> list[object]:
    return [r[0] for r in db.rows("select kind from review_items where status = 'open'")]


def test_low_margin_face_enters_queue(db: Db) -> None:
    face = make_low_margin(db)

    assert db.invoke("consolidate")[0] == 0
    code, output = db.invoke("review", input="s\ns\ns\ns\n")

    assert code == 0
    assert "low_margin" in open_kinds(db)
    assert "low_margin" in output
    assert face[0][:12] in output  # a face key prefix, never a path
    assert json.dumps(face) not in output


def test_yes_answer_writes_correction(db: Db) -> None:
    face = make_low_margin(db)
    db.invoke("consolidate")

    # Oldest first: the low-margin item is queued before the self item. Skip the self item.
    code, _ = db.invoke("review", input="y\ns\n")

    assert code == 0
    assert db.rows("select op, content_hash, face_index from corrections") == [
        ("assign_face", face[0], face[1])
    ]
    assert db.rows("select status, answer from review_items where kind = 'low_margin'") == [
        ("answered", "yes")
    ]
    assert db.rows(
        "select assign_source, needs_review from face_assignments where needs_review=1"
        " or assign_source = 'user'"
    ) == [("user", 0)]


def test_skip_leaves_item_open_when_no_answer_is_given(db: Db) -> None:
    make_low_margin(db)
    db.invoke("consolidate")
    before = open_kinds(db)

    db.invoke("review", input="s\nq\n")

    assert open_kinds(db) == before
    assert db.rows("select count(*) from corrections") == [(0,)]


def test_no_answer_on_low_margin_writes_not_this_person(db: Db) -> None:
    face = make_low_margin(db)
    db.invoke("consolidate")

    db.invoke("review", input="n\nq\n")

    assert db.rows("select op from corrections") == [("not_this_person",)]
    assert db.rows(f"select count(*) from face_assignments where content_hash = '{face[0]}'") == [
        (0,)
    ]


def test_merge_yes_keeps_tombstone_when_owner_confirms(db: Db) -> None:
    db.add_person(0)
    db.add_person(0, tag="a")  # the same identity twice: the pass proposes a merge
    db.invoke("consolidate")
    assert open_kinds(db)[0] == "merge"

    db.invoke("review", input="y\nq\n")

    assert db.rows("select id, merged_into from persons order by id") == [(1, None), (2, 1)]
    assert db.rows("select op from corrections") == [("merge_person",)]
    assert db.rows("select count(*) from face_assignments where person_id = 1") == [(6,)]


def test_merge_is_not_applied_when_owner_skips(db: Db) -> None:
    db.add_person(0)
    db.add_person(0, tag="a")
    db.invoke("consolidate")

    db.invoke("review", input="s\ns\ns\n")

    assert db.rows("select count(*) from persons where merged_into is not null") == [(0,)]
    assert db.rows("select count(*) from persons where is_self = 1") == [(0,)]


def test_self_yes_confirms_self_when_owner_says_yes(db: Db) -> None:
    db.add_person(0)
    db.invoke("consolidate")
    assert open_kinds(db) == ["self"]

    db.invoke("review", input="y\n")

    assert db.rows("select id from persons where is_self = 1") == [(1,)]


def test_self_no_only_closes_item(db: Db) -> None:
    db.add_person(0)
    db.invoke("consolidate")

    db.invoke("review", input="n\n")

    assert db.rows("select count(*) from persons where is_self = 1") == [(0,)]
    assert db.rows("select status, answer from review_items") == [("answered", "no")]
    assert db.rows("select count(*) from corrections") == [(0,)]


def test_people_prints_counts_only_when_listing(db: Db) -> None:
    db.add_person(0, name="Anna")
    db.add_person(1, visible=0)

    code, output = db.invoke("people")
    _, everyone = db.invoke("people", "--all")

    assert code == 0
    assert "faces=3" in output
    assert "unnamed" not in output  # the hidden person is not listed
    assert "unnamed" in everyone and "hidden" in everyone
    assert "0" * 20 not in everyone  # no content hash
    assert str(db.path) not in everyone


def test_correct_refuses_when_person_is_unknown(db: Db) -> None:
    db.add_person(0)

    code, output = db.invoke("correct", "rename", "99", "Bea")

    assert code == 1
    assert "person 99 does not exist" in output
    assert db.rows("select count(*) from corrections") == [(0,)]


def test_correct_refuses_when_person_is_merged(db: Db) -> None:
    db.add_person(0)
    db.add_person(0, tag="a")
    assert db.invoke("correct", "merge", "2", "1")[0] == 0

    code, output = db.invoke("correct", "rename", "2", "Bea")

    assert code == 1
    assert "merged into person 1" in output


def test_correct_assign_moves_face_when_ids_are_valid(db: Db) -> None:
    face = db.add_person(0)[0]
    db.add_person(1)

    code, _ = db.invoke("correct", "assign", f"{face[0][:8]}:{face[1]}", "2")

    assert code == 0
    assert db.rows(
        f"select person_id, assign_source from face_assignments where content_hash = '{face[0]}'"
    ) == [(2, "user")]


def test_correct_rename_and_alias_and_self_when_valid(db: Db) -> None:
    db.add_person(0)

    assert db.invoke("correct", "rename", "1", "Anna")[0] == 0
    assert db.invoke("correct", "add-alias", "1", "Ani")[0] == 0
    assert db.invoke("correct", "confirm-self", "1")[0] == 0

    assert db.rows("select display_name, is_self from persons") == [("Anna", 1)]
    assert db.rows("select alias from person_aliases") == [("Ani",)]


def test_correct_split_makes_new_person_when_faces_are_valid(db: Db) -> None:
    faces = db.add_person(0, 4)

    code, _ = db.invoke("correct", "split", *(f"{h[:8]}:{i}" for h, i in faces[:2]))

    assert code == 0
    assert db.rows("select count(*) from persons where origin = 'user'") == [(1,)]


def test_correct_refuses_when_face_is_unknown(db: Db) -> None:
    db.add_person(0)

    code, output = db.invoke("correct", "assign", "abcdef12:0", "1")

    assert code == 1
    assert "no face matches" in output
