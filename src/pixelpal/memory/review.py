"""The review queue for the owner (ADR 0011; spec 03, ticket 3.5).

An answer writes a correction (or only closes the item) in one writer job. An item the owner
skips stays open. Nothing here runs without an answer: no merge and no "self" without a user act.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.memory.corrections import apply_correction_conn
from pixelpal.memory.people import person_is_live
from pixelpal.times import utc_text

HASH_PREFIX_LENGTH = 12
ANSWER_YES, ANSWER_NO, ANSWER_STALE = "yes", "no", "stale"


@dataclass(frozen=True)
class ReviewItem:
    id: int
    kind: str  # 'merge' | 'low_margin' | 'self' | 'home'
    payload: dict[str, Any]


def open_items(conn: sqlcipher3.Connection, limit: int | None = None) -> list[ReviewItem]:
    rows = conn.execute(
        load_sql("internal/select_open_review_items.sql"), (-1 if limit is None else limit,)
    )
    return [ReviewItem(r[0], r[1], json.loads(r[2])) for r in rows.fetchall()]


def card(item: ReviewItem) -> str:
    """A short card: kind, person ids, face key prefix, margin. Never a path or text."""
    p = item.payload
    if item.kind == "merge":
        return f"[merge] Are person {p['person_a']} and person {p['person_b']} the same person?"
    if item.kind == "low_margin":
        face = f"{p['content_hash'][:HASH_PREFIX_LENGTH]}:{p['face_index']}"
        return (
            f"[low_margin] Is face {face} person {p['person_id']}? "
            f"The model margin was only {float(p['margin']):.3f}."
        )
    if item.kind == "home":
        return (
            f"[home] Is your home the place where you took {p['photo_count']} night photos "
            f"on {p['distinct_nights']} different nights?"
        )
    return f"[self] Is person {p['person_id']} you? It has {p['faces']} faces."


def _is_current(conn: sqlcipher3.Connection, item: ReviewItem) -> bool:
    """The persons an item names must still be live and different (a later merge can change it)."""
    p = item.payload
    if item.kind == "home":
        return True  # tied to L0 photo keys, not to a person
    if item.kind == "merge":
        return (
            person_is_live(conn, p["person_a"])
            and person_is_live(conn, p["person_b"])
            and p["person_a"] != p["person_b"]
        )
    return person_is_live(conn, p["person_id"])


def _write_answer(conn: sqlcipher3.Connection, item: ReviewItem, yes: bool, now: str) -> str:
    p = item.payload
    if not _is_current(conn, item):
        return ANSWER_STALE
    if item.kind == "merge" and yes:
        # The older person is kept; the newer one becomes the tombstone.
        apply_correction_conn(
            conn, "merge_person", now=now, source=p["person_b"], target=p["person_a"]
        )
    elif item.kind == "low_margin":
        face = (p["content_hash"], p["face_index"])
        op = "assign_face" if yes else "not_this_person"
        apply_correction_conn(conn, op, now=now, face=face, person_id=p["person_id"])
    elif item.kind == "home":
        op = "confirm_home" if yes else "reject_home"
        apply_correction_conn(
            conn,
            op,
            now=now,
            key=p["key"],
            lat=p["lat"],
            lon=p["lon"],
            evidence=p["evidence"],
        )
    elif item.kind == "self" and yes:
        apply_correction_conn(conn, "confirm_self", now=now, person_id=p["person_id"])
    # A merge "no" and a self "no" only close the item: no op fits, and the row is not asked twice.
    return ANSWER_YES if yes else ANSWER_NO


def answer_item(writer: Writer, item: ReviewItem, *, yes: bool) -> str:
    """Write the correction for the answer and close the item. Returns the stored answer."""
    stamp = utc_text(datetime.now(UTC))

    def job(conn: sqlcipher3.Connection) -> str:
        answer = _write_answer(conn, item, yes, stamp)
        conn.execute(load_sql("internal/mark_review_item_answered.sql"), (answer, stamp, item.id))
        return answer

    return writer.submit(job).result()
