import sqlcipher3
from tests.unit.test_facts import NOW
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.tombstones import add_tombstone, has_tombstones, is_forgotten

KEY = b"k" * 32


def fresh() -> sqlcipher3.Connection:
    conn = connect_memory()
    migrate(conn, SQL_DIR / "schema")
    return conn


def test_tombstone_matches_only_its_value_when_key_is_the_same() -> None:
    conn = fresh()

    add_tombstone(conn, "file", "abc", KEY, NOW)

    assert is_forgotten(conn, "file", "abc", KEY)
    assert not is_forgotten(conn, "file", "abd", KEY)
    assert not is_forgotten(conn, "file", "abc", b"x" * 32)


def test_has_tombstones_is_false_when_nothing_was_forgotten() -> None:
    assert not has_tombstones(fresh())
