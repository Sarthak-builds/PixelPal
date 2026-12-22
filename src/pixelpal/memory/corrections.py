"""Owner corrections and their replay (ADR 0013; architecture.md section 7.7).

Concept: manual labels survive a re-cluster (Immich `assign_source`). Every correction is one
append-only row in `corrections`, aimed at stable L0 keys (content_hash, face_index). The row is
written first, then its effect runs, both in one writer job. After a full re-derivation,
`replay_corrections` runs the effects again in id order. Each effect is idempotent.

Person ids inside a payload point to persons the owner can see. A derived (model) person with no
face and no owner fact is rebuilt under a new id after a re-cluster; a correction that names it
then has no target and is skipped on replay.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.jobs_common import PLACES_MODEL_ID, STAGE_PLACES, requeue
from pixelpal.memory.faces_assign import (
    DEFAULT_MAX_EXEMPLARS,
    AssignParams,
    FaceId,
    assign_faces,
    face_key,
    final_person,
    split_key,
)
from pixelpal.memory.facts import FactDraft, is_blocked, upsert_fact
from pixelpal.memory.predicates import PREDICATES
from pixelpal.times import utc_text

Payload = dict[str, Any]
Effect = Callable[[sqlcipher3.Connection, FaceId | None, Payload, str], None]


def _fx_assign_face(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    person = final_person(conn, int(payload["person_id"]))
    if face is None or person is None:
        return
    conn.execute(load_sql("internal/delete_face_exemplars.sql"), (face_key(face),))
    conn.execute(load_sql("internal/upsert_user_assignment.sql"), (*face, person, now))
    held = conn.execute(load_sql("internal/count_person_exemplars.sql"), (person,)).fetchone()
    if held[0] < DEFAULT_MAX_EXEMPLARS:
        conn.execute(load_sql("internal/insert_exemplar.sql"), (person, face_key(face), now))


def _fx_merge_person(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Tombstone the source and move its faces and exemplars to the target. No row is deleted."""
    source, target = int(payload["source"]), final_person(conn, int(payload["target"]))
    if target is None or final_person(conn, source) in (None, target):
        return  # target gone, source gone, or already merged: nothing to do
    conn.execute(load_sql("internal/set_person_merged.sql"), (target, source))
    conn.execute(load_sql("internal/move_person_faces.sql"), (target, source))
    conn.execute(load_sql("internal/copy_person_exemplars.sql"), (target, source))
    conn.execute(load_sql("internal/delete_person_exemplars.sql"), (source,))


def _fx_split_person(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Selected faces go to a new owner-made person. Replay re-creates it under the same id."""
    new_id = int(payload["new_person_id"])
    conn.execute(load_sql("internal/insert_user_person_with_id.sql"), (new_id, now))
    for content_hash, face_index in payload["faces"]:
        target = {"person_id": new_id}
        _fx_assign_face(conn, (str(content_hash), int(face_index)), target, now)


def _fx_not_this_person(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Cut a face-to-person link. The row itself blocks the pair for the assigner."""
    person = final_person(conn, int(payload["person_id"]))
    if face is None or person is None:
        return
    conn.execute(load_sql("internal/delete_face_assignment_of_person.sql"), (*face, person))
    conn.execute(load_sql("internal/delete_face_exemplars.sql"), (face_key(face),))


def _fx_rename(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    person = final_person(conn, int(payload["person_id"]))
    if person is not None:
        conn.execute(load_sql("internal/set_person_name.sql"), (payload["display_name"], person))


def _fx_clear_name(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Undo of the first rename of an unnamed person: back to unnamed, on purpose."""
    person = final_person(conn, int(payload["person_id"]))
    if person is not None:
        conn.execute(load_sql("internal/clear_person_name.sql"), (person,))


def _fx_add_alias(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    person = final_person(conn, int(payload["person_id"]))
    if person is not None:
        conn.execute(load_sql("internal/insert_person_alias.sql"), (person, payload["alias"], now))


def _fx_remove_alias(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Undo of add_alias: the inverse is its own row, so replay ends with no alias.

    `keep` is set when an older row gave the alias: the undo then removes nothing.
    """
    person = final_person(conn, int(payload["person_id"]))
    if person is not None and not payload.get("keep"):
        conn.execute(load_sql("internal/delete_person_alias.sql"), (person, payload["alias"]))


def _fx_unassign_face(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Undo of assign_face: the face goes back to the model; the next consolidation may place it."""
    if face is None:
        return
    conn.execute(load_sql("internal/delete_face_assignment.sql"), face)
    conn.execute(load_sql("internal/delete_face_exemplars.sql"), (face_key(face),))


def _fx_allow_person(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Undo of not_this_person: the row is the fact; `select_excluded_persons` reads it."""


def _fx_confirm_self(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """One person is "me". The last confirmation in id order wins."""
    person = final_person(conn, int(payload["person_id"]))
    if person is not None:
        conn.execute(load_sql("internal/clear_self.sql"))
        conn.execute(load_sql("internal/set_self.sql"), (person,))


def _fx_home_answer(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """The row is the fact: `confirmed_home` reads rows in id order. Replay has nothing to redo."""


def _fx_set_place(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """The owner's place for one photo. The place is made again under its id if it is missing."""
    conn.execute(
        load_sql("internal/insert_user_place.sql"),
        (
            payload["place_id"],
            payload["kind"],
            payload["poi_key"],
            payload["name"],
            payload["category"],
            now,
        ),
    )
    conn.execute(
        load_sql("internal/upsert_user_photo_place.sql"),
        (payload["content_hash"], payload["place_id"]),
    )


def _fx_clear_place(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """Undo of set_place: drop the owner's row. The derived row comes back from the stage."""
    conn.execute(load_sql("internal/delete_user_photo_place.sql"), (payload["content_hash"],))


def _fx_rename_place(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    conn.execute(load_sql("internal/set_place_name.sql"), (payload["name"], payload["place_id"]))


def _fx_retract_fact(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    conn.execute(load_sql("internal/close_user_triple_facts.sql"), payload)


def check_retract(conn: sqlcipher3.Connection, payload: Payload) -> None:
    """Retract ends world time of an owner fact. A derived fact would come back at the next run."""
    params = {k: payload[k] for k in ("subject", "predicate", "object")}
    tiers = [r[0] for r in conn.execute(load_sql("internal/select_live_triple_tiers.sql"), params)]
    if not tiers:
        raise ValueError("no live fact with this subject, predicate and object")
    if any(tier != "user" for tier in tiers):
        raise ValueError("retract works on owner facts only; use reject for a derived fact")


def _fx_confirm_fact(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """The row is the answer: `is_blocked` reads the log. Replay has nothing to redo."""


def _fx_reject_fact(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """End record time of the triple's live facts, but only while this is still the newest answer.

    Replay runs rows in id order against the whole log, so an older reject that the owner
    later lifted does nothing.
    """
    triple = (payload["subject"], payload["predicate"], payload["object"])
    if is_blocked(conn, *triple):
        conn.execute(
            load_sql("internal/expire_triple_facts.sql"),
            dict(zip(("subject", "predicate", "object"), triple, strict=True)) | {"now": now},
        )


def _fx_state_fact(
    conn: sqlcipher3.Connection, face: FaceId | None, payload: Payload, now: str
) -> None:
    """The owner states a fact. `upsert_fact` is idempotent: replay restores it after a rebuild."""
    draft = FactDraft(
        subject=payload["subject"],
        predicate=payload["predicate"],
        object=payload["object"],
        valid_from=datetime.fromisoformat(payload["valid_from"]),
        valid_to=None,
        support_count=1,
        confidence=1.0,
        trust_tier="user",
    )
    upsert_fact(conn, draft, PREDICATES, now=datetime.fromisoformat(now))


_EFFECTS: dict[str, Effect] = {
    "assign_face": _fx_assign_face,
    "merge_person": _fx_merge_person,
    "split_person": _fx_split_person,
    "not_this_person": _fx_not_this_person,
    "rename": _fx_rename,
    "clear_name": _fx_clear_name,
    "add_alias": _fx_add_alias,
    "remove_alias": _fx_remove_alias,
    "unassign_face": _fx_unassign_face,
    "allow_person": _fx_allow_person,
    "confirm_self": _fx_confirm_self,
    "confirm_home": _fx_home_answer,
    "reject_home": _fx_home_answer,
    "set_place": _fx_set_place,
    "clear_place": _fx_clear_place,
    "rename_place": _fx_rename_place,
    "reject_fact": _fx_reject_fact,
    "confirm_fact": _fx_confirm_fact,
    "retract_fact": _fx_retract_fact,
    "state_fact": _fx_state_fact,
}
# These ops aim at a photo alone: the row has `content_hash` and no `face_index`.
_PHOTO_OPS = frozenset({"set_place", "clear_place"})


def _face_target(args: dict[str, Any]) -> FaceId | None:
    """The stable key the row points to. A split points to its first selected face."""
    face = args.get("face") or (args["faces"][0] if args.get("faces") else None)
    return None if face is None else (str(face[0]), int(face[1]))


def _payload(args: dict[str, Any]) -> Payload:
    return {k: v for k, v in args.items() if k != "face"}


def _place_by_id(conn: sqlcipher3.Connection, place_id: int) -> Payload:
    """The stored place with this id, as place fields (undo restores an earlier choice)."""
    row = conn.execute(load_sql("internal/select_place_by_id.sql"), (place_id,)).fetchone()
    if row is None:
        raise ValueError(f"place {place_id} does not exist")
    return dict(zip(("place_id", "kind", "poi_key", "name", "category"), row, strict=True))


def _place_for_set(conn: sqlcipher3.Connection, photo: str, text: str, now: str) -> Payload:
    """Pick the place the owner named: a candidate POI of the photo, an old place, or a new area.

    The place id goes in the payload, so replay brings back the same place.
    """
    candidate = conn.execute(load_sql("internal/select_place_candidate_match.sql"), (photo, text))
    match = candidate.fetchone()
    old = conn.execute(load_sql("internal/select_place_match.sql"), (match[0] if match else text,))
    row = old.fetchone()
    if row is not None:
        return {
            "place_id": row[0],
            "kind": row[1],
            "poi_key": row[2],
            "name": row[3],
            "category": row[4],
        }
    fields = ("poi", match[0], match[1], match[2]) if match else ("area", None, text.strip(), None)
    made = conn.execute(load_sql("internal/insert_user_place.sql"), (None, *fields, now))
    return dict(zip(("kind", "poi_key", "name", "category"), fields, strict=True)) | {
        "place_id": made.lastrowid
    }


def _set_place_payload(conn: sqlcipher3.Connection, photo: str, args: Payload, now: str) -> Payload:
    """The place fields of a set_place row, plus the owner's earlier place and the undo mark.

    `args` holds `name` (the owner's text) or `place_id` (an undo that restores a place).
    """
    if "place_id" in args:
        place = _place_by_id(conn, int(args["place_id"]))
    else:
        place = _place_for_set(conn, photo, str(args["name"]), now)
    row = conn.execute(load_sql("internal/select_user_photo_place.sql"), (photo,)).fetchone()
    place["previous_place_id"] = None if row is None else int(row[0])
    return place | ({"undo_of": args["undo_of"]} if "undo_of" in args else {})


def _current_name(conn: sqlcipher3.Connection, person_id: int) -> str | None:
    """The own display name of a person, or None. Stored in a rename row for its undo.

    No merge tombstone is followed: a merged person keeps its own name, and the target's name
    must not be saved as "previous".
    """
    row = conn.execute(
        load_sql("internal/select_person_display_name.sql"), {"id": person_id}
    ).fetchone()
    return None if row is None else row[0]


def _prepare_payload(
    conn: sqlcipher3.Connection, op: str, face: FaceId | None, args: Payload, now: str
) -> tuple[Payload, str | None]:
    """The payload to store, and the photo of a photo-only op. Saves the state an undo needs."""
    payload = _payload(args)
    photo: str | None = None
    if op in _PHOTO_OPS:
        photo = str(payload.pop("content_hash"))
        if op == "set_place":
            payload = _set_place_payload(conn, photo, payload, now)
    if op == "retract_fact":
        check_retract(conn, payload)
    if op == "rename":  # the row must hold the old name, or undo could not restore it
        payload["previous"] = _current_name(conn, int(payload["person_id"]))
    if op == "add_alias":  # an undo must not remove an alias that was already there
        held = conn.execute(
            load_sql("internal/select_person_alias.sql"), (payload["person_id"], payload["alias"])
        )
        payload["already"] = held.fetchone() is not None
    if op == "assign_face" and face is not None:  # undo restores the owner's earlier choice
        row = conn.execute(load_sql("internal/select_user_face_assignment.sql"), face).fetchone()
        payload["previous_person_id"] = None if row is None else int(row[0])
    if op == "split_person":  # the id is made before the row, so the row can name it
        new_id = conn.execute(load_sql("internal/insert_user_person.sql"), (now,)).lastrowid
        payload["new_person_id"] = new_id
    return payload, photo


def apply_correction_conn(conn: sqlcipher3.Connection, op: str, *, now: str, **args: Any) -> int:
    """Append the correction row, then run its effect. Returns the correction id."""
    if op not in _EFFECTS:
        raise ValueError(f"unknown correction op: {op}")
    face = _face_target(args)
    payload, photo = _prepare_payload(conn, op, face, args, now)
    cursor = conn.execute(
        load_sql("internal/insert_correction.sql"),
        (op, *(face or (photo, None)), json.dumps(payload, sort_keys=True), now),
    )
    correction_id = cursor.lastrowid
    assert correction_id is not None
    _EFFECTS[op](conn, face, payload | ({"content_hash": photo} if photo else {}), now)
    if op == "clear_place" and photo is not None:  # the derived row must come back
        requeue(conn, photo, STAGE_PLACES, PLACES_MODEL_ID, datetime.fromisoformat(now))
    return correction_id


def replay_conn(conn: sqlcipher3.Connection, *, since: int = 0, now: str) -> int:
    """Run the effects of rows with id > since, in id order. Appends nothing. Returns the count."""
    rows = conn.execute(load_sql("internal/select_corrections_since.sql"), (since,)).fetchall()
    newest = {r[2]: r[0] for r in rows if r[1] in _PHOTO_OPS}  # last place row of each photo
    for row_id, op, content_hash, face_index, payload in rows:
        if op in _PHOTO_OPS and newest[content_hash] != row_id:
            _keep_place_only(conn, op, payload, now)  # an older choice: only its place matters
            continue
        _run_row(conn, op, content_hash, face_index, payload, now)
    return len(rows)


def _keep_place_only(conn: sqlcipher3.Connection, op: str, payload: str, now: str) -> None:
    """Replay of a replaced photo choice: bring back its place, leave the photo alone."""
    if op != "set_place":
        return
    p: Payload = json.loads(payload)
    row = (p["place_id"], p["kind"], p["poi_key"], p["name"], p["category"], now)
    conn.execute(load_sql("internal/insert_user_place.sql"), row)


def _run_row(
    conn: sqlcipher3.Connection,
    op: str,
    content_hash: str | None,
    face_index: int | None,
    payload: str,
    now: str,
) -> None:
    body: Payload = json.loads(payload)
    if face_index is None:
        if content_hash is not None:
            body["content_hash"] = content_hash
        _EFFECTS[op](conn, None, body, now)
    else:
        _EFFECTS[op](conn, (str(content_hash), int(face_index)), body, now)


def reapply_photo_place_conn(conn: sqlcipher3.Connection, content_hash: str, *, now: str) -> None:
    """After the `places` stage rewrites a photo, put the owner's last choice back (if any)."""
    row = conn.execute(load_sql("internal/select_last_photo_place_correction.sql"), (content_hash,))
    last = row.fetchone()
    if last is not None:
        _run_row(conn, last[1], last[2], last[3], last[4], now)


def recluster_conn(
    conn: sqlcipher3.Connection,
    *,
    model_id: str,
    params: AssignParams,
    now: str,
) -> None:
    """Forced full re-cluster: drop model rows only, assign again, replay corrections.

    The new `model_id` is stamped on the clustered faces: it names the state just derived.
    """
    conn.execute(load_sql("internal/delete_model_assignments.sql"))
    conn.execute(load_sql("internal/delete_orphan_exemplars.sql"))
    conn.execute(load_sql("internal/delete_empty_model_persons.sql"))
    conn.execute(load_sql("internal/set_faces_model_id.sql"), (model_id,))
    keys = conn.execute(load_sql("internal/select_clustered_face_keys.sql")).fetchall()
    faces = [split_key(r[0]) for r in keys]
    assign_faces(conn, faces, params, now=now)
    replay_conn(conn, now=now)


def apply_correction(
    writer: Writer,
    op: str,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    **args: Any,
) -> int:
    """The public entry (spec 03, section Interfaces): one writer job, so one transaction."""
    stamp = utc_text(now())
    return writer.submit(lambda conn: apply_correction_conn(conn, op, now=stamp, **args)).result()


def replay_corrections(
    writer: Writer,
    since: int = 0,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    stamp = utc_text(now())
    return writer.submit(lambda conn: replay_conn(conn, since=since, now=stamp)).result()


def set_place(writer: Writer, content_hash: str, name: str) -> int:
    """Owner's place for a photo: a candidate POI (key or name), a known place, or a new area."""
    return apply_correction(writer, "set_place", content_hash=content_hash, name=name)


def clear_place(writer: Writer, content_hash: str) -> int:
    """Undo of set_place: a new row; the derived place comes back when the stage runs again."""
    return apply_correction(writer, "clear_place", content_hash=content_hash)


def rename_place(writer: Writer, place_id: int, new_name: str) -> int:
    """New name for a place. The id stays; the place becomes a user place."""
    return apply_correction(writer, "rename_place", place_id=place_id, name=new_name)
