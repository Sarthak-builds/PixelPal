"""Intent runners: find_photos. Filled by its own ticket; see spec 07.

`find_photos` needs an embedder, and the pipeline builds that per query. So it is not in
`RUNNERS`: call `build_runner(embedder, settings, text)` and run the runner it returns.
`RUNNERS` stays empty.
"""

from collections.abc import Callable
from typing import Any

import sqlcipher3

from pixelpal.config import Settings
from pixelpal.perception.embedder import Embedder
from pixelpal.query.find_photos import SearchFilters, SearchResult, find_photos
from pixelpal.query.types import PlanResult, Slots
from pixelpal.times import utc_text

Runner = Callable[[sqlcipher3.Connection, Slots], PlanResult]

RUNNERS: dict[str, Runner] = {}


def build_runner(
    embedder: Embedder, settings: Settings, text: str, *, person_place_filters: bool = True
) -> Runner:
    """Build the find_photos runner. The query is the leftover words, else the whole text."""

    def runner(conn: sqlcipher3.Connection, slots: Slots) -> PlanResult:
        filters = _filters_from_slots(slots, person_place_filters)
        results = find_photos(conn, embedder, slots.leftover or text, filters, settings)
        return _plan_result(results)

    return runner


def _filters_from_slots(slots: Slots, person_place_filters: bool = True) -> SearchFilters:
    """Time, people, and places from the slots become hard filters. Eval arms may drop people
    and places (ticket 9.5); the product always keeps them."""
    start = slots.time.start if slots.time else None
    end = slots.time.end if slots.time else None
    people = slots.people if person_place_filters else ()
    places = slots.places if person_place_filters else ()
    return SearchFilters(
        taken_from_utc=utc_text(start) if start else None,
        taken_to_utc=utc_text(end) if end else None,
        person_ids=tuple(dict.fromkeys(int(s.id) for s in people)),
        place_ids=tuple(dict.fromkeys(int(s.id) for s in places)),
    )


def _hits(result: SearchResult) -> str:
    """Which retriever found the photo, at which rank (a provenance line; never shown as text)."""
    return " ".join(f"{h.retriever}#{h.rank}" + ("*" if h.exact else "") for h in result.hits)


def _plan_result(results: list[SearchResult]) -> PlanResult:
    rows: list[dict[str, Any]] = [
        {"content_hash": r.content_hash, "score": r.score, "hits": _hits(r)} for r in results
    ]
    return PlanResult(rows=rows, photo_ids=tuple(r.content_hash for r in results))
