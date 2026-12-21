"""People for the owner: a counts-only listing and checked corrections (spec 03, ticket 3.5).

Nothing here prints a path or text from a photo. Ids and counts only (ADR 0010). Every write goes
through `apply_correction_conn`, so it is a row in `corrections` first, then its effect.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.memory.corrections import apply_correction_conn, check_retract
from pixelpal.memory.faces_assign import FaceId
from pixelpal.memory.predicates import LIVES_IN, RELATION_TO_SELF
from pixelpal.times import utc_text

HEX = frozenset("0123456789abcdef")
MIN_HASH_PREFIX = 6
PERSON_KEYS = ("person_id", "source", "target")


class InputError(ValueError):
    """The owner's input does not name something real. The message is safe to print."""


@dataclass(frozen=True)
class PersonRow:
    id: int
    display_name: str | None
    visible: bool
    is_self: bool
    faces: int
    aliases: int


def list_people(conn: sqlcipher3.Connection, *, include_hidden: bool) -> list[PersonRow]:
    rows = conn.execute(load_sql("internal/select_people_summary.sql"), (int(include_hidden),))
    return [PersonRow(r[0], r[1], bool(r[2]), bool(r[3]), r[4], r[5]) for r in rows.fetchall()]


PICKER_LIMIT = 60


def parse_id(text: str) -> int:
    """A positive whole number typed by the owner. ASCII digits only."""
    if not (text.isascii() and text.isdecimal()) or int(text) < 1:
        raise InputError(f"'{text}' is not a valid id.")
    return int(text)


def person_view(
    conn: sqlcipher3.Connection, person_id: int
) -> tuple[PersonRow, list[PersonRow], list[FaceId]]:
    """One live person, the other live people (move targets) and the person's faces."""
    require_live_person(conn, person_id)
    people = list_people(conn, include_hidden=True)
    person = next((p for p in people if p.id == person_id), None)
    if person is None:
        raise InputError(f"person {person_id} does not exist.")
    return person, [p for p in people if p.id != person_id], person_faces(conn, person_id)


def person_faces(conn: sqlcipher3.Connection, person_id: int) -> list[FaceId]:
    """Faces of one live person for the picker, capped so the page stays small."""
    rows = conn.execute(load_sql("internal/select_person_faces.sql"), (person_id, PICKER_LIMIT))
    return [(str(r[0]), int(r[1])) for r in rows.fetchall()]


def require_faces_of_person(
    conn: sqlcipher3.Connection, person_id: int, faces: Sequence[str]
) -> list[str]:
    """Every face must exist and be assigned to this person. Returns them without repeats.

    At least one face is needed, and no more than the picker shows.
    """
    unique = list(dict.fromkeys(faces))
    if not unique:
        raise InputError("pick at least one face.")
    if len(unique) > PICKER_LIMIT:
        raise InputError(f"pick at most {PICKER_LIMIT} faces at once.")
    for text in unique:
        key = resolve_face(conn, text)
        row = conn.execute(load_sql("internal/select_face_assignment.sql"), key).fetchone()
        if row is None or row[0] != person_id:
            raise InputError(f"face '{text}' does not belong to person {person_id}.")
    return unique


def require_live_person(conn: sqlcipher3.Connection, person_id: int) -> None:
    row = conn.execute(load_sql("internal/select_person_merge.sql"), (person_id,)).fetchone()
    if row is None:
        raise InputError(f"person {person_id} does not exist.")
    if row[0] is not None:
        raise InputError(f"person {person_id} was merged into person {row[0]}.")


def person_is_live(conn: sqlcipher3.Connection, person_id: int) -> bool:
    row = conn.execute(load_sql("internal/select_person_merge.sql"), (person_id,)).fetchone()
    return row is not None and row[0] is None


def resolve_face(conn: sqlcipher3.Connection, text: str) -> FaceId:
    """Read '<content_hash or prefix>:<face_index>'. The prefix must name one stored face."""
    prefix, _, index = text.rpartition(":")
    if not index.isdigit() or len(prefix) < MIN_HASH_PREFIX or not set(prefix) <= HEX:
        raise InputError(f"'{text}' is not a face. Use <photo id>:<face number>.")
    rows = conn.execute(
        load_sql("internal/select_face_by_hash_prefix.sql"), (prefix, int(index))
    ).fetchall()
    if not rows:
        raise InputError(f"no face matches '{text}'.")
    if len(rows) > 1:
        raise InputError(f"'{text}' matches more than one face. Use a longer photo id.")
    return str(rows[0][0]), int(rows[0][1])


def resolve_photo(conn: sqlcipher3.Connection, text: str) -> str:
    """Read a photo id: the content hash or a prefix of at least 6 hex characters."""
    if len(text) < MIN_HASH_PREFIX or not set(text) <= HEX:
        raise InputError(f"'{text}' is not a photo id.")
    rows = conn.execute(load_sql("internal/select_photo_by_hash_prefix.sql"), (text,)).fetchall()
    if not rows:
        raise InputError(f"no photo matches '{text}'.")
    if len(rows) > 1:
        raise InputError(f"'{text}' matches more than one photo. Use a longer photo id.")
    return str(rows[0][0])


def resolve_fact(conn: sqlcipher3.Connection, fact_id: int) -> dict[str, str]:
    """The triple a fact id names. Corrections store the triple, not the id: a rebuild keeps it."""
    row = conn.execute(load_sql("internal/select_fact_triple.sql"), (fact_id,)).fetchone()
    if row is None:
        raise InputError(f"fact {fact_id} does not exist.")
    return {"subject": str(row[0]), "predicate": str(row[1]), "object": str(row[2])}


def _check_fact(conn: sqlcipher3.Connection, op: str, checked: dict[str, Any]) -> None:
    if "fact_id" not in checked:
        return
    checked.update(resolve_fact(conn, int(checked.pop("fact_id"))))
    if op == "retract_fact":
        try:
            check_retract(conn, checked)
        except ValueError as error:
            raise InputError(str(error)) from error


def _lives_in_object(conn: sqlcipher3.Connection, text: str) -> str:
    """The object for `lives_in`: the place id must exist, and it is stored as `place:<id>`."""
    place = str(text).strip()
    if not place.isdigit():
        raise InputError(f"'{place}' is not a place id.")
    found = conn.execute(load_sql("internal/select_place_by_id.sql"), (int(place),)).fetchone()
    if found is None:
        raise InputError(f"place {int(place)} does not exist.")
    return f"place:{int(place)}"


def check_state_fact(
    conn: sqlcipher3.Connection, args: dict[str, Any], relations: Sequence[str]
) -> dict[str, Any]:
    """Turn the owner's statement into a fact payload: `relation_to_self` or `lives_in`."""
    predicate = str(args["predicate"])
    if predicate not in (RELATION_TO_SELF, LIVES_IN):
        raise InputError(f"'{predicate}' is not a predicate you can state.")
    require_live_person(conn, int(args["person_id"]))
    if predicate == LIVES_IN:
        obj = _lives_in_object(conn, str(args["relation"]))
    else:
        relation = str(args["relation"]).strip().lower()
        if relation not in relations:
            raise InputError(
                f"'{args['relation']}' is not a relation. Use: {', '.join(relations)}."
            )
        obj = f"relation:{relation}"
    return {
        "subject": f"person:{int(args['person_id'])}",
        "predicate": predicate,
        "object": obj,
        "valid_from": args["valid_from"],
    }


def _check(conn: sqlcipher3.Connection, op: str, args: dict[str, Any]) -> dict[str, Any]:
    """Validate the owner's input and turn face text into stable keys."""
    checked = dict(args)
    for key in PERSON_KEYS:
        if key in checked:
            require_live_person(conn, int(checked[key]))
    if "content_hash" in checked:
        checked["content_hash"] = resolve_photo(conn, str(checked["content_hash"]))
    if "place_id" in checked:
        found = conn.execute(load_sql("internal/select_place_by_id.sql"), (checked["place_id"],))
        if found.fetchone() is None:
            raise InputError(f"place {checked['place_id']} does not exist.")
    _check_fact(conn, op, checked)
    if "face" in checked:
        checked["face"] = resolve_face(conn, checked["face"])
    if "faces" in checked:
        checked["faces"] = [resolve_face(conn, text) for text in checked["faces"]]
    if op == "merge_person" and checked["source"] == checked["target"]:
        raise InputError("source and target are the same person.")
    for key in ("display_name", "alias", "name"):
        if key in checked and not str(checked[key]).strip():
            raise InputError("the name is empty.")
    return checked


def correct(writer: Writer, op: str, *, relations: Sequence[str] = (), **args: Any) -> int:
    """Check the input, then append the correction and run its effect in one writer job."""
    stamp = utc_text(datetime.now(UTC))

    def job(conn: sqlcipher3.Connection) -> int:
        if op == "state_fact":
            return apply_correction_conn(
                conn, op, now=stamp, **check_state_fact(conn, args, relations)
            )
        return apply_correction_conn(conn, op, now=stamp, **_check(conn, op, args))

    return writer.submit(job).result()
