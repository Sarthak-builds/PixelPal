"""Intent runners: about_entity (spec 07, ticket 7.8). SQL lives in sql/queries/."""

from collections.abc import Callable
from typing import Any

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.query.types import PlanResult, Slot, Slots

Runner = Callable[[sqlcipher3.Connection, Slots], PlanResult]

_ENTITY_KEYS = ("kind", "id", "label", "depth", "detail")


def _entity_params(slots: Slots) -> dict[str, int | str | None] | None:
    """The first slot in the order person, place; None when no slot is set."""
    chosen: tuple[str, Slot] | None = None
    for name, group in (("person_id", slots.people), ("place_id", slots.places)):
        if group:
            chosen = (name, group[0])
            break
    if chosen is None:
        return None
    params: dict[str, int | str | None] = {"person_id": None, "place_id": None}
    params[chosen[0]] = chosen[1].id
    return params


def run_about_entity(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
    params = _entity_params(slots)
    if params is None:
        return PlanResult()
    cursor = conn.execute(load_sql("queries/about_entity.sql"), params)
    names = [column[0] for column in cursor.description]
    rows: list[dict[str, Any]] = []
    for values in cursor.fetchall():
        record = dict(zip(names, values, strict=True))
        rows.append({key: record[key] for key in _ENTITY_KEYS})
    return PlanResult(
        rows=rows,
        episode_ids=tuple(int(r["id"]) for r in rows if r["kind"] == "episode"),
        fact_ids=tuple(int(r["id"]) for r in rows if r["kind"] == "fact"),
    )


RUNNERS: dict[str, Runner] = {
    "about_entity": run_about_entity,
}
