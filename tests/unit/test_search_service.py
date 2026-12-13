from datetime import UTC, datetime

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.service import search_photos
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.query.find_photos import SearchFilters

EMBEDDER = FakeEmbedder()


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add(conn: sqlcipher3.Connection, name: str, taken: datetime, text: str) -> None:
    conn.execute(
        "insert into photos (content_hash, taken_at_utc, recorded_at)"
        " values (?, ?, '2026-01-01T00:00:00Z')",
        (name, taken.strftime("%Y-%m-%dT%H:%M:%SZ")),
    )
    conn.execute(
        "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
        " recorded_at) values (?, ?, 'en', 'fake', 'fake-1', '2026-01-01T00:00:00Z')",
        (name, text),
    )


def test_search_returns_photo_ids_with_provenance_when_text_matches(
    conn: sqlcipher3.Connection,
) -> None:
    add(conn, "p1", datetime(2024, 6, 1, tzinfo=UTC), "goa beach")
    add(conn, "p2", datetime(2024, 7, 1, tzinfo=UTC), "train ticket")

    results = search_photos(conn, EMBEDDER, "beach", SearchFilters())

    assert [r.content_hash for r in results][:1] == ["p1"]
    assert {hit.retriever for hit in results[0].hits} == {"fts"}
    assert results[0].hits[0].rank == 1
