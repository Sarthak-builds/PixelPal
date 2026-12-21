"""Undo of one correction (spec 08, ticket 8.5; architecture.md section 7.7).

Concept: the corrections table is append-only, so an undo is a new row that says the opposite
(ADR 0013). Replay runs both rows in id order and ends in the undone state. Merge and split are
not undoable in v1: their effect moves many rows, and a wrong inverse could corrupt people.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.memory.corrections import apply_correction_conn
from pixelpal.memory.people import InputError, person_is_live
from pixelpal.times import utc_text

# Ops the UI may offer an undo for: the others have no exact inverse in v1.
UNDOABLE_OPS = frozenset({"rename", "add_alias", "assign_face", "not_this_person", "set_place"})


# Ops that touch one target. A newer row of any op in the family means the undo would be stale.
_FAMILIES: dict[str, tuple[str, ...]] = {
    "rename": ("rename",),
    "add_alias": ("add_alias", "remove_alias"),
    "assign_face": ("assign_face", "unassign_face", "not_this_person", "allow_person"),
    "not_this_person": ("assign_face", "unassign_face", "not_this_person", "allow_person"),
    "set_place": ("set_place", "clear_place"),
}


class UndoError(InputError):
    """The correction cannot be undone. The message is safe to print."""


def _face(content_hash: str | None, face_index: int | None) -> tuple[str, int] | None:
    return None if content_hash is None or face_index is None else (content_hash, face_index)


def _inverse(op: str, row: Any, body: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The op and arguments that say the opposite of `row`."""
    face = _face(row[2], row[3])
    if op == "rename":
        return "rename", {"person_id": body["person_id"], "display_name": body.get("previous")}
    if op == "add_alias":
        return "remove_alias", {"person_id": body["person_id"], "alias": body["alias"]}
    if op == "assign_face" and face is not None:
        return "unassign_face", {"face": face}
    if op == "not_this_person" and face is not None:
        return "allow_person", {"face": face, "person_id": body["person_id"]}
    if op == "set_place" and row[2] is not None:
        return "clear_place", {"content_hash": row[2]}
    if op in ("merge_person", "split_person"):
        other = "split" if op == "merge_person" else "merge"
        raise UndoError(f"{op} cannot be undone here. Use {other} to change it back.")
    raise UndoError(f"{op} cannot be undone.")


def _check_fresh(conn: sqlcipher3.Connection, row: Any, body: dict[str, Any]) -> None:
    """Refuse a stale undo: a later row on the same target would be silently overwritten.

    A second undo of the same row is refused by this rule too, because the first undo is a newer
    row on the target.
    """
    op = row[1]
    person = body.get("person_id") if op in ("rename", "add_alias") else None
    if person is not None and not person_is_live(conn, int(person)):
        raise UndoError(f"person {person} was merged or is gone, so this cannot be undone.")
    params = {
        "id": row[0],
        "ops": json.dumps(_FAMILIES[op]),
        "hash": row[2],
        "face": row[3],
        "person": person,
        "alias": body.get("alias") if op == "add_alias" else None,
    }
    if conn.execute(load_sql("internal/count_newer_corrections.sql"), params).fetchone()[0]:
        raise UndoError("a newer correction exists on this item. Undo that one first.")


def undo_conn(conn: sqlcipher3.Connection, correction_id: int, *, now: str) -> int:
    """Append the inverse of one correction and run it. Returns the new correction id."""
    row = conn.execute(load_sql("internal/select_correction_by_id.sql"), (correction_id,))
    found = row.fetchone()
    if found is None:
        raise UndoError(f"correction {correction_id} does not exist.")
    body = json.loads(found[4])
    op, args = _inverse(found[1], found, body)
    _check_fresh(conn, found, body)
    return apply_correction_conn(conn, op, now=now, **args)


def undo_correction(
    writer: Writer, correction_id: int, *, now: Callable[[], datetime] = lambda: datetime.now(UTC)
) -> int:
    """The public entry: one writer job, so one transaction."""
    stamp = utc_text(now())
    return writer.submit(lambda conn: undo_conn(conn, correction_id, now=stamp)).result()
