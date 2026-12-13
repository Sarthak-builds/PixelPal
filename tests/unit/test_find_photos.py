from datetime import UTC, datetime

import numpy as np
import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.config import Settings
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.query.find_photos import SearchFilters, find_photos

EMBEDDER = FakeEmbedder()


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_photo(
    conn: sqlcipher3.Connection, name: str, year: int, concept: str, text: str | None = None
) -> None:
    """A photo taken in `year`, with an image vector equal to the embedding of `concept`."""
    conn.execute(
        "insert into photos (content_hash, taken_at_utc, recorded_at)"
        " values (?, ?, '2026-01-01T00:00:00Z')",
        (name, f"{year}-06-01T10:00:00Z"),
    )
    vector = EMBEDDER.embed_text([concept])[0].astype(np.float32).tobytes()
    conn.execute(
        "insert into vec_img_eg2_768 (content_hash, taken_year, embedding) values (?, ?, ?)",
        (name, year, vector),
    )
    if text is not None:
        conn.execute(
            "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
            " recorded_at) values (?, ?, 'en', 'fake', 'fake-1', '2026-01-01T00:00:00Z')",
            (name, text),
        )


def settings(**changes: object) -> Settings:
    return Settings(**changes)  # type: ignore[arg-type]


def test_hard_filter_applied_before_ranking(conn: sqlcipher3.Connection) -> None:
    # The 2023 photo matches the query perfectly. With depth 1, a filter applied AFTER ranking
    # would keep only that photo and then drop it, leaving nothing.
    add_photo(conn, "old", 2023, "beach", text="beach holiday")
    add_photo(conn, "new", 2024, "mountain", text="mountain trip")

    results = find_photos(
        conn, EMBEDDER, "beach", SearchFilters(year=2024), settings(search_depth=1)
    )

    assert [r.content_hash for r in results] == ["new"]


def test_hard_filter_applied_before_ranking_when_index_knn_is_used(
    conn: sqlcipher3.Connection,
) -> None:
    add_photo(conn, "old", 2023, "beach")
    add_photo(conn, "new", 2024, "mountain")

    results = find_photos(
        conn,
        EMBEDDER,
        "beach",
        SearchFilters(year=2024),
        settings(search_depth=1, search_exact_threshold=0),
    )

    assert [r.content_hash for r in results] == ["new"]


def test_small_candidate_set_uses_exact_numpy(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "a", 2024, "beach")
    add_photo(conn, "b", 2024, "mountain")

    results = find_photos(conn, EMBEDDER, "beach", SearchFilters(), settings())

    assert results[0].content_hash == "a"
    img = [h for h in results[0].hits if h.retriever == "img"]
    assert [(h.rank, h.exact) for h in img] == [(1, True)]


def test_large_candidate_set_uses_vec_index_when_over_threshold(
    conn: sqlcipher3.Connection,
) -> None:
    add_photo(conn, "a", 2024, "beach")
    add_photo(conn, "b", 2024, "mountain")

    results = find_photos(
        conn, EMBEDDER, "beach", SearchFilters(), settings(search_exact_threshold=1)
    )

    img = [h for h in results[0].hits if h.retriever == "img"]
    assert results[0].content_hash == "a"
    assert [h.exact for h in img] == [False]


def test_result_lists_each_retriever_that_hit_when_text_and_image_agree(
    conn: sqlcipher3.Connection,
) -> None:
    add_photo(conn, "a", 2024, "beach", text="goa beach sunset")
    add_photo(conn, "b", 2024, "mountain", text="snow")

    results = find_photos(conn, EMBEDDER, "beach", SearchFilters(), settings())

    assert results[0].content_hash == "a"
    assert {h.retriever for h in results[0].hits} == {"fts", "img"}


def test_date_range_excludes_photo_when_outside_range(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "jun", 2024, "beach")
    add_photo(conn, "dec", 2024, "beach")
    conn.execute("update photos set taken_at_utc = '2024-12-01T00:00:00Z' where content_hash='dec'")
    window = SearchFilters(
        start=datetime(2024, 11, 1, tzinfo=UTC), end=datetime(2025, 1, 1, tzinfo=UTC)
    )

    results = find_photos(conn, EMBEDDER, "beach", window, settings())

    assert [r.content_hash for r in results] == ["dec"]


def test_date_range_keeps_hits_when_index_top_results_fall_outside_range(
    conn: sqlcipher3.Connection,
) -> None:
    for n in range(4):
        add_photo(conn, f"jun{n}", 2024, "beach")
    add_photo(conn, "dec", 2024, "mountain")
    conn.execute("update photos set taken_at_utc = '2024-12-01T00:00:00Z' where content_hash='dec'")
    window = SearchFilters(
        start=datetime(2024, 11, 1, tzinfo=UTC), end=datetime(2025, 1, 1, tzinfo=UTC)
    )

    results = find_photos(
        conn, EMBEDDER, "beach", window, settings(search_depth=2, search_exact_threshold=0)
    )

    assert [r.content_hash for r in results] == ["dec"]
