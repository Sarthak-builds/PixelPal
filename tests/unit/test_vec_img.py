from pathlib import Path

import numpy as np
import pytest
import sqlcipher3

from pixelpal.db.connection import open_encrypted
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.perception.embedder import FakeEmbedder

KEY = "ab" * 32


@pytest.fixture
def conn(tmp_path: Path) -> sqlcipher3.Connection:
    db = open_encrypted(tmp_path / "t.db", KEY)
    migrate(db, SQL_DIR / "schema")
    return db


def insert(conn: sqlcipher3.Connection, name: str, year: int, vector: np.ndarray) -> None:
    conn.execute(
        "insert into vec_img_eg2_768(content_hash, taken_year, embedding) values (?, ?, ?)",
        (name, year, vector.astype(np.float32).tobytes()),
    )


def test_knn_returns_nearest_within_year_when_filtered(conn: sqlcipher3.Connection) -> None:
    vectors = FakeEmbedder().embed_images([b"a", b"b", b"c"])
    insert(conn, "a", 2023, vectors[0])
    insert(conn, "b", 2024, vectors[1])
    insert(conn, "c", 2024, vectors[2])

    rows = conn.execute(
        "select content_hash from vec_img_eg2_768"
        " where embedding match ? and k = 2 and taken_year = 2024 order by distance",
        (vectors[1].tobytes(),),
    ).fetchall()

    assert [r[0] for r in rows] == ["b", "c"]


def test_insert_rejected_when_vector_has_wrong_dimension(conn: sqlcipher3.Connection) -> None:
    with pytest.raises(sqlcipher3.Error):
        insert(conn, "x", 2024, np.ones(10))
