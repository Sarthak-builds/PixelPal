"""Forget by kind and text id, shared by `pp forget` and the web UI (one source of truth)."""

from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.forget import (
    dependents,
    forget_document_conn,
    forget_person_conn,
    forget_photo_conn,
)
from pixelpal.memory.people import InputError, require_live_person, resolve_photo

KINDS = ("photo", "person", "document")


def _number(text: str, kind: str) -> int:
    if not (text.isascii() and text.isdecimal()):
        raise InputError(f"'{text}' is not a {kind} id.")
    return int(text)


def preview(conn: sqlcipher3.Connection, kind: str, target: str) -> dict[str, int]:
    """Counts of what a forget would remove. Reads only; changes nothing."""
    if kind == "photo":
        return {"photos": 1, "derived": len(dependents(conn, "photo", resolve_photo(conn, target)))}
    if kind == "person":
        person = _number(target, kind)
        require_live_person(conn, person)
        ids = conn.execute(load_sql("internal/select_person_closure.sql"), {"p": person})
        return {"persons": len(ids.fetchall())}
    document = _number(target, kind)
    rows = conn.execute(load_sql("internal/select_document_photo_hashes.sql"), (document,))
    count = len(rows.fetchall())
    if count == 0:
        raise InputError(f"document {document} does not exist.")
    return {"photos": count}


def sweep_needles(conn: sqlcipher3.Connection, kind: str, target: str) -> list[str]:
    """Strings that must not stay in the file after the forget (for the physical sweep)."""
    if kind == "photo":
        return [resolve_photo(conn, target)]
    if kind == "document":
        rows = conn.execute(
            load_sql("internal/select_document_photo_hashes.sql"), (_number(target, kind),)
        )
        return [str(r[0]) for r in rows.fetchall()]
    return []


def forget_target(
    conn: sqlcipher3.Connection, kind: str, target: str, *, now: datetime, hmac_key: bytes
) -> None:
    if kind == "photo":
        forget_photo_conn(conn, resolve_photo(conn, target), now=now, hmac_key=hmac_key)
    elif kind == "person":
        require_live_person(conn, _number(target, kind))
        forget_person_conn(conn, int(target), now=now, hmac_key=hmac_key)
    else:
        try:
            forget_document_conn(conn, _number(target, kind), now=now, hmac_key=hmac_key)
        except ValueError as error:
            raise InputError(str(error)) from error
