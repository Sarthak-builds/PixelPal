"""Undo of one correction (spec 08, ticket 8.5; architecture.md section 7.7).

Concept: the corrections table is append-only, so an undo is a new row that says the opposite
(ADR 0013). Replay runs both rows in id order and ends in the undone state. Merge and split are
not undoable in v1: their effect moves many rows, and a wrong inverse could corrupt people.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, NamedTuple

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.memory.corrections import apply_correction_conn
from pixelpal.memory.faces_assign import final_person
from pixelpal.memory.people import InputError, person_is_live
from pixelpal.times import utc_text


class UndoError(InputError):
    """The correction cannot be undone. The message is safe to print."""


class CorrectionRow(NamedTuple):
    """One row of `corrections`, with its payload read."""

    id: int
    op: str
    content_hash: str | None
    face_index: int | None
    body: dict[str, Any]

    @property
    def face(self) -> tuple[str, int] | None:
        if self.content_hash is None or self.face_index is None:
            return None
        return (self.content_hash, self.face_index)


Inverse = tuple[str, dict[str, Any]]


def _saved(row: CorrectionRow, key: str) -> Any:
    """A value an apply-time row must hold for its undo. Older rows lack it: refuse, no guess."""
    if key not in row.body:
        raise UndoError(
            f"correction {row.id} is too old to undo: it did not save the earlier state."
        )
    return row.body[key]


def _inv_rename(row: CorrectionRow) -> Inverse:
    return "rename", {"person_id": row.body["person_id"], "display_name": _saved(row, "previous")}


def _inv_add_alias(row: CorrectionRow) -> Inverse:
    return "remove_alias", {"person_id": row.body["person_id"], "alias": row.body["alias"]}


def _inv_assign_face(row: CorrectionRow) -> Inverse:
    """Back to the owner's earlier person, or unassigned when there was none.

    Limit: an earlier assignment by the model is not restored. The face stays unassigned until
    the next consolidation places it again.
    """
    previous = _saved(row, "previous_person_id")
    if previous is None:
        return "unassign_face", {"face": row.face}
    return "assign_face", {"face": row.face, "person_id": previous}


def _inv_not_this_person(row: CorrectionRow) -> Inverse:
    return "allow_person", {"face": row.face, "person_id": row.body["person_id"]}


def _inv_set_place(row: CorrectionRow) -> Inverse:
    """Back to the owner's earlier place, or no owner place when there was none."""
    previous = _saved(row, "previous_place_id")
    if previous is None:
        return "clear_place", {"content_hash": row.content_hash}
    return "set_place", {"content_hash": row.content_hash, "place_id": previous}


def _check_face_kept(conn: sqlcipher3.Connection, row: CorrectionRow) -> None:
    """A split can move the face after the assignment; undo would then touch the wrong person."""
    assert row.face is not None
    held = conn.execute(load_sql("internal/select_face_assignment.sql"), row.face).fetchone()
    now_person = None if held is None else final_person(conn, int(held[0]))
    if now_person != final_person(conn, int(row.body["person_id"])):
        raise UndoError("the face was moved to another person, so this cannot be undone.")


@dataclass(frozen=True)
class _Undoable:
    """Everything the undo of one op needs, in one place."""

    family: tuple[str, ...]  # a newer row of any of these ops on the target makes the undo stale
    inverse: Callable[[CorrectionRow], Inverse]
    by_person: bool = False  # the target is one person
    by_alias: bool = False  # the target is one alias
    extra_check: Callable[[sqlcipher3.Connection, CorrectionRow], None] | None = None


_FACE_FAMILY = ("assign_face", "unassign_face", "not_this_person", "allow_person")

# The one table of undoable ops. Others have no exact inverse in v1.
_UNDOABLE: dict[str, _Undoable] = {
    "rename": _Undoable(("rename",), _inv_rename, by_person=True),
    "add_alias": _Undoable(
        ("add_alias", "remove_alias"), _inv_add_alias, by_person=True, by_alias=True
    ),
    "assign_face": _Undoable(_FACE_FAMILY, _inv_assign_face, extra_check=_check_face_kept),
    "not_this_person": _Undoable(_FACE_FAMILY, _inv_not_this_person),
    "set_place": _Undoable(("set_place", "clear_place"), _inv_set_place),
}
# Ops that only an undo writes. A row of these is never offered an undo.
_INVERSE_OPS = frozenset({"remove_alias", "unassign_face", "allow_person", "clear_place"})


def is_undoable(op: str) -> bool:
    """Whether the UI may offer an undo for a new correction of this op."""
    return op in _UNDOABLE


def _load_row(conn: sqlcipher3.Connection, correction_id: int) -> CorrectionRow:
    found = conn.execute(load_sql("internal/select_correction_by_id.sql"), (correction_id,))
    raw = found.fetchone()
    if raw is None:
        raise UndoError(f"correction {correction_id} does not exist.")
    return CorrectionRow(raw[0], raw[1], raw[2], raw[3], json.loads(raw[4]))


def _find_rule(row: CorrectionRow) -> _Undoable:
    if row.op in _INVERSE_OPS or "undo_of" in row.body:
        raise UndoError(f"correction {row.id} is itself an undo. Make the change again instead.")
    rule = _UNDOABLE.get(row.op)
    if rule is None:
        if row.op in ("merge_person", "split_person"):
            other = "split" if row.op == "merge_person" else "merge"
            raise UndoError(f"{row.op} cannot be undone here. Use {other} to change it back.")
        raise UndoError(f"{row.op} cannot be undone.")
    return rule


def _check_fresh(conn: sqlcipher3.Connection, row: CorrectionRow, rule: _Undoable) -> None:
    """Refuse a stale undo: a later row on the same target would be silently overwritten.

    A second undo of the same row is refused by this rule too, because the first undo is a newer
    row on the target.
    """
    person = row.body.get("person_id")
    if person is not None and not person_is_live(conn, int(person)):
        raise UndoError(f"person {person} was merged or is gone, so this cannot be undone.")
    params = {
        "id": row.id,
        "ops": json.dumps(rule.family),
        "hash": row.content_hash,
        "face": row.face_index,
        "person": person if rule.by_person else None,
        "alias": row.body.get("alias") if rule.by_alias else None,
    }
    if conn.execute(load_sql("internal/count_newer_corrections.sql"), params).fetchone()[0]:
        raise UndoError("a newer correction exists on this item. Undo that one first.")
    if rule.extra_check is not None:
        rule.extra_check(conn, row)


def undo_conn(conn: sqlcipher3.Connection, correction_id: int, *, now: str) -> int:
    """Append the inverse of one correction and run it. Returns the new correction id."""
    row = _load_row(conn, correction_id)
    rule = _find_rule(row)
    _check_fresh(conn, row, rule)
    op, args = rule.inverse(row)
    # `undo_of` marks the new row as an inverse, so it is never undone itself.
    return apply_correction_conn(conn, op, now=now, undo_of=row.id, **args)


def undo_correction(
    writer: Writer, correction_id: int, *, now: Callable[[], datetime] = lambda: datetime.now(UTC)
) -> int:
    """The public entry: one writer job, so one transaction."""
    stamp = utc_text(now())
    return writer.submit(lambda conn: undo_conn(conn, correction_id, now=stamp)).result()
