"""Render a plan result as an English answer with chips (spec 07, ticket 7.10).

Text uses only the row keys of each intent. Rows may hold more keys; they are never shown.
Names are data: they are inserted as text, never read as instructions.
"""

from collections.abc import Callable
from typing import Any

from pixelpal.query.types import Answer, Chip, PlanResult, Slot, Slots

Row = dict[str, Any]
UNKNOWN_PLACE = "an unknown place"
NOTHING = "I found nothing for that."
OUT_OF_SCOPE = "I can't answer that yet."


def _place(name: object) -> str:
    return str(name) if name else UNKNOWN_PLACE


def _day(value: object) -> str:
    return str(value)[:10]


def _who_with(r: Row) -> str:
    name = r.get("name") or f"person {r['person_id']}"
    return f"{name} ({r['episodes']} episodes)"


def _last_seen(r: Row) -> str:
    return f"{_day(r['start_utc'])} to {_day(r['end_utc'])} at {_place(r.get('place_name'))}"


def _where(r: Row) -> str:
    place = _place(r.get("place_name"))
    where = f"{place}, {r['locality']}" if r.get("locality") else place
    return f"{where} ({r['episodes']} episodes)"


def _timeline(r: Row) -> str:
    return (
        f"{_day(r['start_utc'])} to {_day(r['end_utc'])}: "
        f"{r['photo_count']} photos at {_place(r.get('place_name'))}"
    )


def _document(r: Row) -> str:
    return f"{r['doc_type']} {r['masked_number']} ({r['photo_count']} photos)"


def _entity(r: Row) -> str:
    detail = f": {r['detail']}" if r.get("detail") else ""
    return f"{r['kind']} {r['label']}{detail}"


_LINE: dict[str, Callable[[Row], str]] = {
    "who_with": _who_with,
    "last_seen_person": _last_seen,
    "where_was_i": _where,
    "timeline": _timeline,
    "find_document": _document,
    "about_entity": _entity,
    "fact_search": lambda r: str(r["text"]),
}
_HEAD = {
    "who_with": "You were with:",
    "last_seen_person": "Last seen:",
    "where_was_i": "You were at:",
    "timeline": "Timeline:",
    "find_document": "Documents:",
    "about_entity": "What I know:",
    "fact_search": "What I know:",
}


def _body(intent: str, rows: list[Row]) -> str:
    if intent == "count_events":
        return f"I found {rows[0]['count']} events."
    if intent == "find_photos":
        return f"I found {len(rows)} photos."
    lines = [f"- {_LINE[intent](r)}" for r in rows]
    return "\n".join([_HEAD[intent], *lines])


def _chips(slots: Slots) -> list[Chip]:
    chips = [
        Chip(s.kind, s.text, s.id) for s in (*slots.people, *slots.places, *slots.document_types)
    ]
    if slots.time is not None:
        label = f"{slots.time.start:%Y-%m-%d} to {slots.time.end:%Y-%m-%d}"
        chips.append(Chip("time", label, "time"))
    return chips


def _ambiguous(candidates: tuple[Slot, ...]) -> tuple[str, list[Chip]]:
    question = "Did you mean " + " or ".join(s.text for s in candidates) + "?"
    return question, [Chip(s.kind, s.text, s.id) for s in candidates]


def render(
    intent: str, plan: PlanResult, slots: Slots, *, provenance_id: int | None = None
) -> Answer:
    if intent == "out_of_scope":
        return Answer(OUT_OF_SCOPE, provenance_id=provenance_id)
    text = _body(intent, plan.rows) if plan.rows else NOTHING
    chips = _chips(slots)
    if slots.ambiguous:
        question, extra = _ambiguous(slots.ambiguous)
        text, chips = f"{text}\n{question}", [*chips, *extra]
    return Answer(text, plan.photo_ids, tuple(chips), provenance_id)
