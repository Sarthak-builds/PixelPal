"""Intent runners: find_document, about_entity (spec 07, ticket 7.8). SQL lives in sql/queries/."""

from collections.abc import Callable
from typing import Any

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.query.types import PlanResult, Slot, Slots

Runner = Callable[[sqlcipher3.Connection, Slots], PlanResult]

_DOCUMENT_KEYS = ("document_id", "doc_type", "masked_number", "photo_count")
_ENTITY_KEYS = ("kind", "id", "label", "depth", "detail")


def _split_ids(text: str | None) -> list[str]:
    return [] if not text else text.split(",")


def _unique(values: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def run_find_document(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    doc_type = str(slots.document_types[0].id) if slots.document_types else None
    cursor = conn.execute(load_sql("queries/find_document.sql"), {"doc_type": doc_type})
    names = [column[0] for column in cursor.description]
    rows: list[dict[str, Any]] = []
    photos: list[str] = []
    fact_ids: list[int] = []
    for values in cursor.fetchall():
        record = dict(zip(names, values, strict=True))
        rows.append({key: record[key] for key in _DOCUMENT_KEYS})
        photos.extend(sorted(_split_ids(record["photos"])))
        fact_ids.extend(int(item) for item in _split_ids(record["fact_ids"]))
    return PlanResult(
        rows=rows,
        fact_ids=tuple(dict.fromkeys(fact_ids)),
        photo_ids=_unique(photos),
    )


def _entity_params(slots: Slots) -> dict[str, int | str | None] | None:
    """The first slot in the order person, place, document type; None when no slot is set."""
    chosen: tuple[str, Slot] | None = None
    for name, group in (
        ("person_id", slots.people),
        ("place_id", slots.places),
        ("doc_type", slots.document_types),
    ):
        if group:
            chosen = (name, group[0])
            break
    if chosen is None:
        return None
    params: dict[str, int | str | None] = {"person_id": None, "place_id": None, "doc_type": None}
    params[chosen[0]] = chosen[1].id
    return params


def run_about_entity(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    params = _entity_params(slots)
    if params is None:
        return PlanResult()
    cursor = conn.execute(load_sql("queries/about_entity.sql"), params)
    names = [column[0] for column in cursor.description]
    rows: list[dict[str, Any]] = []
    photos: list[str] = []
    for values in cursor.fetchall():
        record = dict(zip(names, values, strict=True))
        rows.append({key: record[key] for key in _ENTITY_KEYS})
        photos.extend(sorted(_split_ids(record["photos"])))
    return PlanResult(
        rows=rows,
        episode_ids=tuple(int(r["id"]) for r in rows if r["kind"] == "episode"),
        fact_ids=tuple(int(r["id"]) for r in rows if r["kind"] == "fact"),
        photo_ids=_unique(photos),
    )


RUNNERS: dict[str, Runner] = {
    "find_document": run_find_document,
    "about_entity": run_about_entity,
}
