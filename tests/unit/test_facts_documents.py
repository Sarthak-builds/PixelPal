from datetime import UTC, datetime

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.facts import current_facts
from pixelpal.memory.facts_documents import derive_holds_facts

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
STAMP = "2026-12-13T12:00:00Z"


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_self(conn: sqlcipher3.Connection, person_id: int = 1) -> None:
    conn.execute(
        "insert into persons (id, origin, is_self, recorded_at) values (?, 'user', 1, ?)",
        (person_id, STAMP),
    )


def add_document(
    conn: sqlcipher3.Connection,
    doc_type: str = "aadhaar",
    *,
    photos: dict[str, str | None] | None = None,
    confidence: float = 0.95,
    masked: str = "XXXX XXXX 1234",
) -> int:
    """One document entity; `photos` maps content_hash to taken_at_utc."""
    shown = photos if photos is not None else {"h1": "2024-05-01T10:00:00Z"}
    document_id = int(
        conn.execute(
            "insert into documents (doc_type, number_hmac, masked_number, recorded_at)"
            " values (?, ?, ?, ?) returning id",
            (doc_type, f"hmac-{doc_type}-{masked}", masked, STAMP),
        ).fetchone()[0]
    )
    for content_hash, taken in shown.items():
        conn.execute(
            "insert into photos (content_hash, taken_at_utc, recorded_at) values (?, ?, ?)",
            (content_hash, taken, STAMP),
        )
        conn.execute(
            "insert into doc_detections (content_hash, doc_type, confidence, masked_number,"
            " number_hmac, signals, recorded_at) values (?, ?, ?, ?, ?, '[]', ?)",
            (content_hash, doc_type, confidence, masked, f"hmac-{doc_type}-{masked}", STAMP),
        )
        conn.execute(
            "insert into document_photos (document_id, content_hash) values (?, ?)",
            (document_id, content_hash),
        )
    return document_id


def test_holds_fact_created_when_document_checksum_valid(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    document_id = add_document(conn, "aadhaar")

    written = derive_holds_facts(conn, now=NOW)

    facts = current_facts(conn, at=NOW)
    assert written == 1
    assert [(f.subject, f.predicate, f.object) for f in facts] == [
        ("person:1", "holds_aadhaar", f"document:{document_id}")
    ]
    assert facts[0].trust_tier == "deterministic"


def test_no_fact_when_self_unconfirmed(conn: sqlcipher3.Connection) -> None:
    conn.execute(
        "insert into persons (id, origin, is_self, recorded_at) values (1, 'user', 0, ?)", (STAMP,)
    )
    add_document(conn, "aadhaar")

    written = derive_holds_facts(conn, now=NOW)

    assert written == 0
    assert conn.execute("select count(*) from facts").fetchone() == (0,)
    assert conn.execute("select count(*) from derivations").fetchone() == (0,)


def test_fact_object_is_document_id_not_number(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    document_id = add_document(conn, "pan", masked="ABCDE1234F")

    derive_holds_facts(conn, now=NOW)

    assert conn.execute("select object from facts").fetchall() == [(f"document:{document_id}",)]


def test_valid_from_is_first_seen_photo_time(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_document(
        conn,
        "aadhaar",
        photos={"h2": "2025-01-02T08:00:00Z", "h1": "2024-05-01T10:00:00Z", "h3": None},
    )

    derive_holds_facts(conn, now=NOW)

    assert conn.execute("select valid_from from facts").fetchall() == [("2024-05-01T10:00:00Z",)]


def test_fact_not_created_twice_when_step_rerun(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_document(conn, "aadhaar")
    derive_holds_facts(conn, now=NOW)
    before = [conn.execute(f"select count(*) from {t}").fetchone() for t in ("facts", "lineage")]

    again = derive_holds_facts(conn, now=NOW)

    after = [conn.execute(f"select count(*) from {t}").fetchone() for t in ("facts", "lineage")]
    assert again == 0
    assert after == before
    assert conn.execute("select count(*) from derivations").fetchone() == (1,)


def test_fact_has_lineage_to_photo_hashes(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_document(conn, "aadhaar", photos={"h1": "2024-05-01T10:00:00Z", "h2": None})

    derive_holds_facts(conn, now=NOW)

    fact_id = str(conn.execute("select id from facts").fetchone()[0])
    rows = conn.execute(
        "select output_kind, output_id, input_kind, input_id from lineage order by input_id"
    ).fetchall()
    assert rows == [("fact", fact_id, "photo", "h1"), ("fact", fact_id, "photo", "h2")]


def test_no_fact_when_confidence_below_threshold_for_non_aadhaar(
    conn: sqlcipher3.Connection,
) -> None:
    add_self(conn)
    add_document(conn, "passport", confidence=0.85, masked="P XXXX 567")

    assert derive_holds_facts(conn, now=NOW) == 0


def test_dl_fact_uses_holds_dl_predicate(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_document(conn, "driving_licence", confidence=0.92, masked="DL XXXX 9876")

    derive_holds_facts(conn, now=NOW)

    assert conn.execute("select predicate, confidence from facts").fetchall() == [
        ("holds_dl", 0.92)
    ]


def test_no_document_number_in_facts_when_step_ran(conn: sqlcipher3.Connection) -> None:
    add_self(conn)
    add_document(conn, "aadhaar", masked="XXXX XXXX 1234")
    add_document(conn, "pan", masked="ABCDE1234F", photos={"h9": "2024-06-01T10:00:00Z"})
    derive_holds_facts(conn, now=NOW)
    needles = [r[0] for r in conn.execute("select masked_number from documents").fetchall()]
    needles += [r[0] for r in conn.execute("select number_hmac from documents").fetchall()]

    cells = " ".join(
        str(v) for row in conn.execute("select * from facts").fetchall() for v in row
    ) + " ".join(str(v) for row in conn.execute("select * from lineage").fetchall() for v in row)

    assert conn.execute("select count(*) from facts").fetchone() == (2,)
    assert not [n for n in needles if n in cells]
