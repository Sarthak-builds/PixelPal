"""Hard forget (ADR 0005, ADR 0013; architecture.md section 7.8).

The closure walks `lineage` upward from a photo: every output that came from it, directly or
through another output. Call the `_conn` functions inside one writer job (one transaction).
"""

import json
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import SQL_DIR, load_sql
from pixelpal.db.tombstones import add_tombstone
from pixelpal.db.writer import Writer
from pixelpal.memory.audit import write_audit

Node = tuple[str, str]


def dependents(conn: sqlcipher3.Connection, kind: str, node_id: str) -> list[Node]:
    """All outputs that depend on (kind, id), nearest first. A cycle cannot loop forever."""
    seen: set[Node] = {(kind, node_id)}
    order: list[Node] = []
    frontier: list[Node] = [(kind, node_id)]
    while frontier:
        step: Node = frontier.pop(0)
        for row in conn.execute(load_sql("internal/select_dependents.sql"), step).fetchall():
            node: Node = (str(row[0]), str(row[1]))
            if node not in seen:
                seen.add(node)
                order.append(node)
                frontier.append(node)
    return order


def forget_photo_conn(
    conn: sqlcipher3.Connection, content_hash: str, *, now: datetime, hmac_key: bytes
) -> None:
    """Delete one photo and everything derived from it, in the caller's transaction.

    Derived rows (facts, episodes) that depended on the photo go too; the next consolidation
    builds them again from the photos that stay.
    """
    closure = dependents(conn, "photo", content_hash)
    episodes = conn.execute(
        load_sql("internal/select_photo_episode_ids.sql"), {"h": content_hash}
    ).fetchall()
    params = {
        "h": content_hash,
        "eps": json.dumps([r[0] for r in episodes]),
        "facts": json.dumps([int(i) for k, i in closure if k == "fact"]),
        "nodes": json.dumps([f"{k}:{i}" for k, i in closure]),
    }
    for statement in sorted((SQL_DIR / "forget").glob("*.sql")):
        conn.execute(statement.read_text(encoding="utf-8"), params)
    add_tombstone(conn, "photo", content_hash, hmac_key, now)
    _audit(conn, "photo", content_hash, now, hmac_key)


def forget_photo(writer: Writer, content_hash: str, *, hmac_key: bytes, now: datetime) -> None:
    """One transaction for the rows, then compaction (VACUUM cannot run inside a transaction)."""
    writer.submit(
        lambda conn: forget_photo_conn(conn, content_hash, now=now, hmac_key=hmac_key)
    ).result()
    writer.submit(_compact).result()


def forget_person(writer: Writer, person_id: int, *, hmac_key: bytes, now: datetime) -> None:
    writer.submit(
        lambda conn: forget_person_conn(conn, person_id, now=now, hmac_key=hmac_key)
    ).result()
    writer.submit(_compact).result()


def forget_document(writer: Writer, document_id: int, *, hmac_key: bytes, now: datetime) -> None:
    writer.submit(
        lambda conn: forget_document_conn(conn, document_id, now=now, hmac_key=hmac_key)
    ).result()
    writer.submit(_compact).result()


def compact(writer: Writer) -> None:
    """VACUUM and cut the WAL, so freed pages and old frames hold no deleted data."""
    writer.submit(_compact).result()


def _compact(conn: sqlcipher3.Connection) -> None:
    conn.execute(load_sql("internal/vacuum.sql"))
    conn.execute(load_sql("internal/checkpoint_truncate.sql"))


def physical_sweep(conn: sqlcipher3.Connection, needles: list[str]) -> list[str]:
    """Names of tables that still hold any needle, shadow tables included (ADR 0005).

    The one place that builds a SELECT from a table name: the names come from `sqlite_master`,
    never from a request, and an identifier cannot be a bound parameter.
    """
    found: list[str] = []
    for (name,) in conn.execute(load_sql("internal/select_table_names.sql")).fetchall():
        quoted = '"' + str(name).replace('"', '""') + '"'
        try:
            rows = conn.execute(f"select * from {quoted}").fetchall()  # noqa: S608
        except sqlcipher3.OperationalError:
            continue  # a virtual table that a plain select cannot read has no stored text to leak
        if any(_holds(value, needles) for row in rows for value in row):
            found.append(str(name))
    return found


def _holds(value: object, needles: list[str]) -> bool:
    if isinstance(value, bytes):
        return any(n.encode() in value for n in needles)
    return isinstance(value, str) and any(n in value for n in needles)


def forget_person_conn(
    conn: sqlcipher3.Connection, person_id: int, *, now: datetime, hmac_key: bytes
) -> None:
    """Delete a person, everyone merged into it, their faces, and facts about them.

    The photos stay. Each photo that held one of their faces gets a `faces` tombstone, so the
    faces stage does not detect the face again (ADR 0013).
    """
    ids = [
        r[0] for r in conn.execute(load_sql("internal/select_person_closure.sql"), {"p": person_id})
    ]
    persons = json.dumps(ids)
    faces = conn.execute(
        load_sql("internal/select_person_face_hashes.sql"), {"persons": persons}
    ).fetchall()
    params = {
        "persons": persons,
        "pnodes": json.dumps([f"person:{i}" for i in ids]),
        "keys": json.dumps([f"{h}:{i}" for h, i in faces]),
    }
    for statement in sorted((SQL_DIR / "forget_person").glob("*.sql")):
        conn.execute(statement.read_text(encoding="utf-8"), params)
    for content_hash in sorted({h for h, _ in faces}):
        add_tombstone(conn, "faces", content_hash, hmac_key, now)
    _audit(conn, "person", str(person_id), now, hmac_key)


def forget_document_conn(
    conn: sqlcipher3.Connection, document_id: int, *, now: datetime, hmac_key: bytes
) -> None:
    """Forget every photo of the document, then the entity and its number HMAC.

    A tombstone of `(doc_type, number_hmac)` stops the `docs` stage from making the entity again
    for another photo of the same card.
    """
    found = conn.execute(load_sql("internal/select_document_for_forget.sql"), (document_id,))
    row = found.fetchone()
    if row is None:
        raise ValueError(f"document {document_id} does not exist")
    photos = conn.execute(load_sql("internal/select_document_photo_hashes.sql"), (document_id,))
    params = {"dnode": f"document:{document_id}", "d": document_id}
    for statement in sorted((SQL_DIR / "forget_document").glob("*.sql")):
        conn.execute(statement.read_text(encoding="utf-8"), params)
    for (content_hash,) in photos.fetchall():
        forget_photo_conn(conn, content_hash, now=now, hmac_key=hmac_key)
    conn.execute(load_sql("internal/delete_document.sql"), params)  # no-op once its photos are gone
    add_tombstone(conn, "document", f"{row[0]}|{row[1]}", hmac_key, now)
    _audit(conn, "document", str(document_id), now, hmac_key)


def _audit(conn: sqlcipher3.Connection, kind: str, target: str, now: datetime, key: bytes) -> None:
    """One row per forget. The target goes in as a keyed HMAC only, never as an id or a hash."""
    write_audit(
        conn, "forget", now, route=f"forget:{kind}", hmac_key=key, request=target, status="ok"
    )
