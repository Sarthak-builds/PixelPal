"""Shared types of the query pipeline (spec 07). Later stages import these; none redefines them."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, TypedDict, get_args
from zoneinfo import ZoneInfo

Intent = Literal[
    "who_with",
    "find_document",
    "last_seen_person",
    "count_events",
    "where_was_i",
    "find_photos",
    "timeline",
    "about_entity",
    "out_of_scope",
]
INTENTS: tuple[str, ...] = get_args(Intent)  # one list of names: the Literal above
SlotKind = Literal["person", "place", "document_type"]


@dataclass(frozen=True)
class TimeRange:
    """Half-open range `[start, end)`. Both ends carry a time zone."""

    start: datetime
    end: datetime


@dataclass(frozen=True)
class Slot:
    kind: SlotKind
    id: int | str  # person id, place id, or document type name
    text: str  # the words of the query that matched
    score: float  # fuzzy score, 0 to 100


@dataclass(frozen=True)
class Slots:
    people: tuple[Slot, ...] = ()
    places: tuple[Slot, ...] = ()
    document_types: tuple[Slot, ...] = ()
    time: TimeRange | None = None
    leftover: str = ""  # words no slot took; they go to vector and FTS retrieval
    ambiguous: tuple[Slot, ...] = field(default=())  # two candidates within 5 points


@dataclass(frozen=True)
class ArmSwitches:
    """Eval-only switches (spec 09, ticket 9.5). The defaults are the product behaviour."""

    person_place_filters: bool = True  # photo search uses slots.people and slots.places
    episode_intents: bool = True  # episode intents run; off, they fall back to photo search


@dataclass(frozen=True)
class Chip:
    kind: str
    label: str
    slot_id: int | str | None = None


@dataclass(frozen=True)
class Answer:
    text: str
    photo_ids: tuple[str, ...] = ()
    chips: tuple[Chip, ...] = ()
    provenance_id: int | None = None


@dataclass(frozen=True)
class PlanResult:
    """What one intent SQL gave: display rows, and the ids the answer used (its provenance)."""

    rows: list[dict[str, Any]] = field(default_factory=list)
    episode_ids: tuple[int, ...] = ()
    fact_ids: tuple[int, ...] = ()
    photo_ids: tuple[str, ...] = ()


class QueryState(TypedDict, total=False):
    raw: str
    text: str  # normalized
    now: datetime
    home_tz: ZoneInfo
    time: TimeRange | None
    slots: Slots
    intent: str
    intent_score: float
    intent_margin: float
    intent_source: str
    rows: list[Any]
    plan: PlanResult
    answer: Answer


Stage = Callable[[QueryState], dict[str, Any]]
