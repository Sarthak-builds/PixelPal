"""Implicit follow-up session: the newest query's intent, slots and results (spec 07, ticket 7.6).

One implicit session per database (ADR 0020). The newest row is the previous query. It holds
slot kind and id only, never the matched words, and result ids. It never holds query text.
"""

import json
from datetime import UTC, datetime, timedelta

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.query.types import Slots
from pixelpal.times import utc_text

# Start values from ADR 0014. Tune them after real use.
INHERIT_AFTER = timedelta(minutes=30)
PURGE_AFTER = timedelta(days=7)


def _slot_records(slots: Slots) -> list[dict[str, object]]:
    chosen = (*slots.people, *slots.places, *slots.document_types)
    return [{"kind": slot.kind, "id": slot.id} for slot in chosen]


def _has_slot(slots: Slots) -> bool:
    return bool(slots.people or slots.places or slots.document_types or slots.time is not None)


def record_session(
    conn: sqlcipher3.Connection,
    now: datetime,
    intent: str,
    slots: Slots,
    result_ids: list[str],
) -> None:
    """Store the query's intents, slot ids and result ids, then drop rows older than 7 days."""
    conn.execute(
        load_sql("internal/insert_session.sql"),
        (utc_text(now), intent, json.dumps(_slot_records(slots)), json.dumps(result_ids)),
    )
    purge_sessions(conn, now)


def inherited_intent(
    conn: sqlcipher3.Connection,
    now: datetime,
    *,
    has_intent: bool,
    slots: Slots,
    new: bool,
) -> str | None:
    """Return the previous intent for a slot-only follow-up, or None when it does not apply."""
    if new or has_intent or not _has_slot(slots):
        return None
    row = conn.execute(load_sql("internal/select_newest_session.sql")).fetchone()
    if row is None:
        return None
    intent, at_utc = row
    if intent == "out_of_scope":
        return None
    age = now.astimezone(UTC) - _parse_utc(at_utc)
    return None if age >= INHERIT_AFTER else str(intent)


def purge_sessions(conn: sqlcipher3.Connection, now: datetime) -> int:
    """Delete session rows older than 7 days and return how many went."""
    cutoff = utc_text(now.astimezone(UTC) - PURGE_AFTER)
    cursor = conn.execute(load_sql("internal/delete_old_sessions.sql"), (cutoff,))
    return cursor.rowcount


def _parse_utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))
