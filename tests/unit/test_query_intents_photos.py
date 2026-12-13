# ruff: noqa: F811 - the conn fixture is imported and used by name
import sqlcipher3
from tests.unit.test_find_photos import EMBEDDER, add_photo, conn, settings  # noqa: F401

from pixelpal.perception.embedder import FakeEmbedder, Vectors
from pixelpal.query.find_photos import SearchFilters, find_photos
from pixelpal.query.intents_photos import build_runner
from pixelpal.query.types import Slots

_NOW = "2026-01-01T00:00:00Z"


class RecordingEmbedder(FakeEmbedder):
    """Fake embedder that also records the queries it is asked to embed."""

    def __init__(self) -> None:
        super().__init__()
        self.queries: list[str] = []

    def embed_text(self, queries: list[str]) -> Vectors:
        self.queries.extend(queries)
        return super().embed_text(queries)


def assign_face(
    conn: sqlcipher3.Connection, content_hash: str, face_index: int, person: int
) -> None:
    conn.execute(
        "insert into face_assignments"
        " (content_hash, face_index, person_id, assign_source, assigned_at)"
        " values (?, ?, ?, 'model', ?)",
        (content_hash, face_index, person, _NOW),
    )


def test_time_filter_keeps_only_photos_in_range(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "in", 2024, "beach")
    add_photo(conn, "out", 2023, "beach")
    filters = SearchFilters(
        taken_from_utc="2024-01-01T00:00:00Z", taken_to_utc="2025-01-01T00:00:00Z"
    )

    results = find_photos(conn, EMBEDDER, "beach", filters, settings())

    assert [r.content_hash for r in results] == ["in"]


def test_person_filter_requires_all_persons(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "both", 2024, "beach")
    add_photo(conn, "only_one", 2024, "beach")
    assign_face(conn, "both", 0, 1)
    assign_face(conn, "both", 1, 2)
    assign_face(conn, "only_one", 0, 1)
    filters = SearchFilters(person_ids=(1, 2))

    results = find_photos(conn, EMBEDDER, "beach", filters, settings())

    assert [r.content_hash for r in results] == ["both"]


def test_place_filter_keeps_any_listed_place(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "a", 2024, "beach")
    add_photo(conn, "b", 2024, "beach")
    add_photo(conn, "none", 2024, "beach")
    conn.execute("insert into photo_places (content_hash, score, place_id) values ('a', 1.0, 1)")
    conn.execute("insert into photo_places (content_hash, score, place_id) values ('b', 1.0, 2)")
    filters = SearchFilters(place_ids=(1, 2))

    results = find_photos(conn, EMBEDDER, "beach", filters, settings())

    assert sorted(r.content_hash for r in results) == ["a", "b"]


def test_old_callers_unchanged_when_new_filters_empty(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "a", 2024, "beach")
    add_photo(conn, "b", 2023, "mountain")
    legacy = find_photos(conn, EMBEDDER, "beach", SearchFilters(year=2024), settings())
    empty = find_photos(
        conn,
        EMBEDDER,
        "beach",
        SearchFilters(
            year=2024,
            taken_from_utc=None,
            taken_to_utc=None,
            person_ids=(),
            place_ids=(),
        ),
        settings(),
    )

    assert [r.content_hash for r in legacy] == ["a"]
    assert [r.content_hash for r in empty] == [r.content_hash for r in legacy]


def test_runner_uses_leftover_words_as_query(conn: sqlcipher3.Connection) -> None:
    embedder = RecordingEmbedder()
    add_photo(conn, "beach", 2024, "beach")
    runner = build_runner(embedder, settings(), "find my beach photos")

    runner(conn, Slots(leftover="beach"))

    assert embedder.queries == ["beach"]


def test_runner_returns_photo_ids_in_rank_order(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "a", 2024, "beach")
    add_photo(conn, "b", 2024, "mountain")
    runner = build_runner(EMBEDDER, settings(), "beach")

    plan = runner(conn, Slots(leftover="beach"))

    expected = find_photos(conn, EMBEDDER, "beach", SearchFilters(), settings())
    assert plan.photo_ids == tuple(r.content_hash for r in expected)
    assert [row["content_hash"] for row in plan.rows] == list(plan.photo_ids)
    assert plan.photo_ids[0] == "a"
