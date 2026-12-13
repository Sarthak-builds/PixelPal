import random
import shutil
from pathlib import Path

import pytest
import sqlcipher3
import sqlite_vec

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR

UNICODE = "fts_photo_text"
TRIGRAM = "fts_photo_text_trigram"
WORDS = ["goa", "beach", "invoice", "receipt", "chai", "train", "ticket", "नमस्ते", "भारत", "पासपोर्ट"]


def connect_memory() -> sqlcipher3.Connection:
    connection = sqlcipher3.connect(":memory:")
    connection.enable_load_extension(True)
    sqlite_vec.load(connection)
    connection.enable_load_extension(False)
    return connection


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_photo(conn: sqlcipher3.Connection, name: str, text: str) -> int:
    conn.execute(
        "insert into photos (content_hash, recorded_at) values (?, '2026-01-01T00:00:00Z')",
        (name,),
    )
    cursor = conn.execute(
        "insert into photo_text (content_hash, text_masked, language, engine, model_id,"
        " recorded_at) values (?, ?, 'en', 'fake', 'fake-1', '2026-01-01T00:00:00Z')",
        (name, text),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def match(conn: sqlcipher3.Connection, table: str, query: str) -> set[str]:
    rows = conn.execute(
        f"select p.content_hash from {table} f join photo_text p on p.id = f.rowid"  # noqa: S608
        f" where {table} match ?",
        (query,),
    ).fetchall()
    return {row[0] for row in rows}


def random_cycles(conn: sqlcipher3.Connection, cycles: int, seed: int) -> None:
    rng = random.Random(seed)
    live: list[str] = []
    for n in range(cycles):
        action = rng.choice(["insert", "update", "delete"]) if live else "insert"
        text = " ".join(rng.choices(WORDS, k=rng.randint(1, 5)))
        if action == "insert":
            name = f"h{n}"
            add_photo(conn, name, text)
            live.append(name)
        elif action == "update":
            conn.execute(
                "update photo_text set text_masked = ? where content_hash = ?",
                (text, rng.choice(live)),
            )
        else:
            name = live.pop(rng.randrange(len(live)))
            conn.execute("delete from photo_text where content_hash = ?", (name,))
    conn.commit()


def assert_integrity(conn: sqlcipher3.Connection) -> None:
    for table in (UNICODE, TRIGRAM):
        # Raises sqlcipher3.DatabaseError when the index differs from the content table.
        conn.execute(f"insert into {table} ({table}, rank) values ('integrity-check', 1)")


def test_migrate_accepts_gap_when_0004_is_missing(tmp_path: Path) -> None:
    schema = tmp_path / "schema"
    shutil.copytree(SQL_DIR / "schema", schema)
    next(schema.glob("0004_*.sql")).unlink()

    applied = migrate(connect_memory(), schema)

    assert 4 not in applied
    # The gap is the point; later migrations may be added without touching this test.
    assert applied[:4] == [1, 2, 3, 5]


def test_fts_consistent_after_random_updates(conn: sqlcipher3.Connection) -> None:
    random_cycles(conn, cycles=500, seed=7)

    assert_integrity(conn)


@pytest.mark.integration
def test_fts_consistent_after_10k_random_cycles(conn: sqlcipher3.Connection) -> None:
    random_cycles(conn, cycles=10_000, seed=11)

    assert_integrity(conn)


def test_trigram_matches_substring(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "a", "airport boarding pass")

    assert match(conn, TRIGRAM, '"oardin"') == {"a"}
    assert match(conn, UNICODE, '"oardin"') == set()


def test_fts_forgets_row_when_text_deleted(conn: sqlcipher3.Connection) -> None:
    add_photo(conn, "a", "airport boarding pass")
    conn.execute("delete from photo_text where content_hash = 'a'")

    assert match(conn, UNICODE, "airport") == set()
    assert match(conn, TRIGRAM, '"airport"') == set()


def test_secure_delete_is_on_when_migrated(conn: sqlcipher3.Connection) -> None:
    for table in (UNICODE, TRIGRAM):
        row = conn.execute(f"select v from {table}_config where k = 'secure-delete'").fetchone()
        assert row == (1,)


# Golden Hindi test. Fixed fake strings; results below were MEASURED (SQLite FTS5, 2026-12-13).
# unicode61 keeps only letters and digits in tokens. Devanagari vowel signs and the virama are
# combining marks, so it splits a Hindi word at every mark: भारत becomes the tokens भ, र, त.
# Whole-word and prefix queries still match (the query splits the same way). A quoted part of a
# word such as "पास" or "मस्त" does not match. A word without the marks (भरत) is one token, so it
# does not match a भारत query (measured: no false hit). trigram indexes every 3-character
# window, so any part of 3 or more characters matches; 1-2 character queries match nothing.
HINDI_CARD = "भारत सरकार पासपोर्ट नमस्ते"


@pytest.fixture
def hindi(conn: sqlcipher3.Connection) -> sqlcipher3.Connection:
    add_photo(conn, "card", HINDI_CARD)
    add_photo(conn, "other", "भरत")
    return conn


@pytest.mark.parametrize("query", ["सरकार", "पासपोर्ट", "नमस्ते", "पास*"])
def test_both_tokenizers_match_hindi_word_when_query_is_whole_word_or_prefix(
    hindi: sqlcipher3.Connection, query: str
) -> None:
    assert match(hindi, UNICODE, query) == {"card"}
    assert match(hindi, TRIGRAM, f'"{query.rstrip("*")}"') == {"card"}


def test_unicode61_does_not_match_word_without_marks_when_query_has_marks(
    hindi: sqlcipher3.Connection,
) -> None:
    assert match(hindi, UNICODE, "भारत") == {"card"}
    assert match(hindi, TRIGRAM, '"भारत"') == {"card"}


def test_unicode61_misses_inner_part_of_word_when_query_is_quoted_part(
    hindi: sqlcipher3.Connection,
) -> None:
    assert match(hindi, UNICODE, '"पास"') == set()
    assert match(hindi, TRIGRAM, '"पास"') == {"card"}


def test_trigram_matches_inner_part_of_hindi_word_when_part_has_three_characters(
    hindi: sqlcipher3.Connection,
) -> None:
    assert match(hindi, TRIGRAM, '"मस्त"') == {"card"}
    assert match(hindi, UNICODE, '"मस्त"') == set()


def test_trigram_matches_nothing_when_query_has_two_characters(
    hindi: sqlcipher3.Connection,
) -> None:
    assert match(hindi, TRIGRAM, '"रत"') == set()
