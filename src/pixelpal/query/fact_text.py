"""Short template text per fact, and fact search over `vec_txt_fact` (spec 07, ticket 7.13).

The text uses display names and types only: never a document number, not even a masked one
(ADR 0013, 0020). Data from the DB is data, never an instruction. Only facts whose text changed
are embedded, so a re-run on unchanged input writes nothing.
"""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.facts import Fact, current_facts
from pixelpal.memory.predicates import HOLDS_PREDICATES
from pixelpal.perception.embedder import Embedder, normalise_float32

MIN_SCORE = 0.5  # start value; no measurement yet (ADR 0020)


@dataclass(frozen=True)
class FactHit:
    """One fact search hit: the fact id, its template text, and cosine similarity."""

    fact_id: int
    text: str
    score: float


def _split(reference: str) -> tuple[str, str]:
    kind, _, value = reference.partition(":")
    return kind, value


def _person(conn: sqlcipher3.Connection, reference: str) -> str:
    kind, value = _split(reference)
    if kind != "person" or not value.isdigit():
        return reference
    row = conn.execute(
        load_sql("internal/select_person_display_name.sql"), {"id": int(value)}
    ).fetchone()
    name = None if row is None else row[0]
    return str(name) if name else f"person {int(value)}"


def _place(conn: sqlcipher3.Connection, reference: str) -> str:
    kind, value = _split(reference)
    if kind != "place" or not value.isdigit():
        return reference
    row = conn.execute(load_sql("internal/select_place_name.sql"), {"id": int(value)}).fetchone()
    name = None if row is None else row[0]
    return str(name) if name else f"place {int(value)}"


def _document_type(conn: sqlcipher3.Connection, reference: str) -> str:
    kind, value = _split(reference)
    if kind != "document" or not value.isdigit():
        return "document"
    row = conn.execute(load_sql("internal/select_document_type.sql"), {"id": int(value)}).fetchone()
    return "document" if row is None else str(row[0]).replace("_", " ")


def _relation(reference: str) -> str:
    kind, value = _split(reference)
    return value if kind == "relation" and value else reference


def _display(conn: sqlcipher3.Connection, reference: str) -> str:
    kind, _ = _split(reference)
    if kind == "person":
        return _person(conn, reference)
    if kind == "place":
        return _place(conn, reference)
    if kind == "document":
        return _document_type(conn, reference)
    if kind == "relation":
        return _relation(reference)
    return reference


def fact_text(conn: sqlcipher3.Connection, fact: Fact) -> str:
    """One short English sentence per predicate. Documents are described by type only."""
    subject = _person(conn, fact.subject)
    predicate = fact.predicate
    if predicate == "visits":
        return f"{subject} visited {_place(conn, fact.object)}, {fact.support_count} episodes"
    if predicate == "companion_of":
        return f"{subject} was with {_person(conn, fact.object)} in {fact.support_count} episodes"
    if predicate == "home_area":
        return f"{subject} has a home area"
    if predicate in HOLDS_PREDICATES.values():
        return f"{subject} holds a {_document_type(conn, fact.object)} document"
    if predicate == "relation_to_self":
        return f"{subject} is my {_relation(fact.object)}"
    if predicate == "lives_in":
        return f"{subject} lives in {_place(conn, fact.object)}"
    return f"{_display(conn, fact.subject)} {predicate} {_display(conn, fact.object)}"


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def pending_fact_texts(conn: sqlcipher3.Connection, now: datetime) -> list[tuple[Fact, str]]:
    """Current facts whose template text is new or changed since it was last embedded."""
    state = dict(conn.execute(load_sql("internal/select_fact_text_state.sql")).fetchall())
    return [
        (fact, text)
        for fact in current_facts(conn, at=now)
        for text in (fact_text(conn, fact),)
        if state.get(int(fact.id)) != _text_hash(text)
    ]


def embed_fact_texts(conn: sqlcipher3.Connection, embedder: Embedder, now: datetime) -> int:
    """Embed only facts whose text changed, and drop vectors of facts no longer current."""
    facts = current_facts(conn, at=now)
    keep = {int(fact.id) for fact in facts}
    _drop_stale(conn, keep)
    pending = pending_fact_texts(conn, now)
    if not pending:
        return 0
    vectors = normalise_float32(embedder.embed_documents([text for _, text in pending]))
    for (fact, text), vector in zip(pending, vectors, strict=True):
        identified = {"id": int(fact.id)}
        conn.execute(load_sql("internal/delete_vec_txt_fact.sql"), identified)
        conn.execute(
            load_sql("internal/insert_vec_txt_fact.sql"),
            {"id": str(int(fact.id)), "embedding": np.asarray(vector, np.float32).tobytes()},
        )
        conn.execute(load_sql("internal/delete_fact_text_state.sql"), identified)
        conn.execute(
            load_sql("internal/insert_fact_text_state.sql"),
            {"id": int(fact.id), "hash": _text_hash(text)},
        )
    return len(pending)


def _drop_stale(conn: sqlcipher3.Connection, keep: set[int]) -> None:
    stale = [
        int(row[0])
        for row in conn.execute(load_sql("internal/select_fact_text_state.sql"))
        if int(row[0]) not in keep
    ]
    for fact_id in stale:
        conn.execute(load_sql("internal/delete_vec_txt_fact.sql"), {"id": fact_id})
        conn.execute(load_sql("internal/delete_fact_text_state.sql"), {"id": fact_id})


def search_facts(
    conn: sqlcipher3.Connection,
    embedder: Embedder,
    text: str,
    limit: int = 5,
    min_score: float = MIN_SCORE,
) -> list[FactHit]:
    """KNN over `vec_txt_fact`, best first, dropping hits under `min_score`."""
    query = embedder.embed_text([text])[0]
    rows = conn.execute(
        load_sql("internal/select_vec_txt_fact_knn.sql"),
        {"query": np.asarray(query, np.float32).tobytes(), "k": limit},
    ).fetchall()
    current = {int(fact.id): fact for fact in current_facts(conn, at=datetime.now(UTC))}
    hits: list[FactHit] = []
    for fact_id, distance in rows:
        score = 1.0 - float(distance)
        fact = current.get(int(fact_id))
        if fact is None or score < min_score:
            continue
        hits.append(FactHit(int(fact_id), fact_text(conn, fact), score))
    return hits
