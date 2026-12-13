import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import sqlcipher3
from conftest import FakeKeyStore
from tests.unit.test_cli_index_stages import prepare
from tests.unit.test_fts import connect_memory
from typer.testing import CliRunner

from pixelpal.db.connection import open_encrypted
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.facts import Fact, FactId
from pixelpal.perception.embedder import FakeEmbedder, Vectors, normalise_float32
from pixelpal.query.fact_text import embed_fact_texts, fact_text, search_facts

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
STAMP = "2026-12-13T12:00:00Z"
VALID = datetime(2024, 5, 1, 10, 0, tzinfo=UTC)


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def add_person(conn: sqlcipher3.Connection, person_id: int, name: str | None = None) -> None:
    conn.execute(
        "insert into persons (id, display_name, visible, origin, recorded_at)"
        " values (?, ?, 1, 'model', ?)",
        (person_id, name, STAMP),
    )


def add_place(conn: sqlcipher3.Connection, place_id: int, name: str) -> None:
    conn.execute(
        "insert into places (id, kind, name, trust_tier, created_at_utc)"
        " values (?, 'poi', ?, 'deterministic', ?)",
        (place_id, name, STAMP),
    )


def add_document(conn: sqlcipher3.Connection, doc_type: str, masked: str) -> int:
    document_id = int(
        conn.execute(
            "insert into documents (doc_type, number_hmac, masked_number, recorded_at)"
            " values (?, ?, ?, ?) returning id",
            (doc_type, f"hmac-{masked}", masked, STAMP),
        ).fetchone()[0]
    )
    return document_id


def add_fact_row(
    conn: sqlcipher3.Connection,
    subject: str,
    predicate: str,
    obj: str,
    *,
    support: int = 1,
    expired_at: str | None = None,
) -> Fact:
    fact_id = int(
        conn.execute(
            "insert into facts (fact_key, subject, predicate, object, valid_from, recorded_at,"
            " support_count, confidence, trust_tier, expired_at)"
            " values (?, ?, ?, ?, ?, ?, ?, 1.0, 'deterministic', ?) returning id",
            (
                f"key-{subject}-{predicate}-{obj}",
                subject,
                predicate,
                obj,
                VALID.isoformat(),
                STAMP,
                support,
                expired_at,
            ),
        ).fetchone()[0]
    )
    return _fact(fact_id, subject, predicate, obj, support, expired_at)


def _fact(
    fact_id: int,
    subject: str,
    predicate: str,
    obj: str,
    support: int = 1,
    expired_at: str | None = None,
) -> Fact:
    expired = None if expired_at is None else datetime.fromisoformat(expired_at)
    return Fact(
        id=FactId(fact_id),
        subject=subject,
        predicate=predicate,
        object=obj,
        valid_from=VALID,
        valid_to=None,
        recorded_at=NOW,
        expired_at=expired,
        support_count=support,
        confidence=1.0,
        trust_tier="deterministic",
    )


class WordEmbedder:
    """Deterministic similarity stand-in: each lowercase word lights one dimension."""

    dim = 768

    def _vector(self, text: str) -> Vectors:
        vector = np.zeros(self.dim, dtype=np.float32)
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            index = int(hashlib.sha256(word.encode()).hexdigest(), 16) % self.dim
            vector[index] += 1.0
        if not vector.any():
            vector[0] = 1.0
        return normalise_float32(np.stack([vector]))[0]

    def embed_documents(self, texts: list[str]) -> Vectors:
        return np.stack([self._vector(text) for text in texts])

    def embed_text(self, queries: list[str]) -> Vectors:
        return np.stack([self._vector(query) for query in queries])

    def embed_images(self, images: list[bytes]) -> Vectors:
        raise NotImplementedError


def test_fact_text_uses_names_and_types_not_numbers(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Asha")
    document_id = add_document(conn, "aadhaar", "XXXX XXXX 4321")
    fact = add_fact_row(conn, "person:1", "holds_aadhaar", f"document:{document_id}")

    text = fact_text(conn, fact)

    assert "Asha" in text and "aadhaar" in text
    assert not any(digit in text for digit in "4321")


def test_only_changed_facts_are_embedded(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Asha")
    add_place(conn, 1, "Goa")
    add_fact_row(conn, "person:1", "visits", "place:1", support=3)
    embedder = FakeEmbedder()

    assert embed_fact_texts(conn, embedder, NOW) == 1
    assert embed_fact_texts(conn, embedder, NOW) == 0

    conn.execute("update persons set display_name = 'Asha R' where id = 1")
    assert embed_fact_texts(conn, embedder, NOW) == 1


def test_expired_fact_vector_is_removed(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Asha")
    add_place(conn, 1, "Goa")
    add_fact_row(conn, "person:1", "visits", "place:1", support=3)
    embed_fact_texts(conn, FakeEmbedder(), NOW)

    conn.execute("update facts set expired_at = ?", (STAMP,))

    assert embed_fact_texts(conn, FakeEmbedder(), NOW) == 0
    assert conn.execute("select count(*) from vec_txt_fact").fetchone()[0] == 0
    assert conn.execute("select count(*) from fact_text_state").fetchone()[0] == 0


def test_search_returns_the_best_fact_first(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Asha")
    add_person(conn, 2, "Ravi")
    add_place(conn, 1, "Goa")
    add_fact_row(conn, "person:1", "visits", "place:1", support=3)
    add_fact_row(conn, "person:1", "companion_of", "person:2", support=3)
    embedder = WordEmbedder()
    embed_fact_texts(conn, embedder, NOW)

    hits = search_facts(conn, embedder, "Asha Goa")

    assert hits and "Goa" in hits[0].text


def test_search_drops_hits_under_min_score(conn: sqlcipher3.Connection) -> None:
    add_person(conn, 1, "Asha")
    add_place(conn, 1, "Goa")
    add_fact_row(conn, "person:1", "visits", "place:1", support=3)
    embedder = WordEmbedder()
    embed_fact_texts(conn, embedder, NOW)

    assert search_facts(conn, embedder, "visited") == []


def seed_fact(tmp_path: Path, key_store: FakeKeyStore) -> None:
    conn: sqlcipher3.Connection = open_encrypted(
        tmp_path / "data" / "pixelpal.db", str(key_store.key)
    )
    try:
        conn.execute(
            "insert into persons (id, display_name, visible, origin, recorded_at)"
            " values (1, 'Asha', 0, 'user', ?)",
            (STAMP,),
        )
        conn.execute(
            "insert into facts (fact_key, subject, predicate, object, valid_from,"
            " recorded_at, support_count, confidence, trust_tier)"
            " values ('k1', 'person:1', 'relation_to_self', 'relation:mother', ?, ?, 1, 1.0,"
            " 'user')",
            (VALID.isoformat(), STAMP),
        )
        conn.commit()
    finally:
        conn.close()


def test_index_prints_the_embedded_fact_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key_store: FakeKeyStore
) -> None:
    runner, app = prepare(tmp_path, monkeypatch, key_store)
    seed_fact(tmp_path, key_store)

    result: CliRunner.Result = runner.invoke(app, ["index"])  # type: ignore[arg-type]

    assert result.exit_code == 0, result.output
    assert "1 fact texts embedded" in result.output
