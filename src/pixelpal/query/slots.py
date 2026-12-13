"""Slot extraction: match query words to a per-query gazetteer with RapidFuzz (ADR 0014, 0020).

The gazetteer is rebuilt from the DB on every query. No cache. Fuzzy scores use
`rapidfuzz.fuzz.ratio` on whole word n-grams, so a name never matches inside another word.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass

import sqlcipher3
from rapidfuzz import fuzz

from pixelpal.db.sql import load_sql
from pixelpal.query.types import Slot, SlotKind, Slots

_DOCUMENT_TYPES: dict[str, str] = {
    "aadhaar": "aadhaar",
    "aadhar": "aadhaar",
    "adhaar": "aadhaar",
    "aadhaar card": "aadhaar",
    "aadhar card": "aadhaar",
    "pan": "pan",
    "pan card": "pan",
    "passport": "passport",
    "licence": "driving_licence",
    "license": "driving_licence",
    "driving licence": "driving_licence",
    "driving license": "driving_licence",
    "dl": "driving_licence",
}
_RELATION_WORDS: dict[str, str] = {
    "mom": "mother",
    "mother": "mother",
    "mummy": "mother",
    "maa": "mother",
    "dad": "father",
    "father": "father",
    "papa": "father",
    "brother": "sibling",
    "sister": "sibling",
    "sibling": "sibling",
    "bhai": "sibling",
    "behen": "sibling",
    "wife": "partner",
    "husband": "partner",
    "partner": "partner",
    "son": "child",
    "daughter": "child",
    "child": "child",
    "friend": "friend",
    "relative": "relative",
    "colleague": "colleague",
}
_CUTOFF_SHORT = 90.0
_CUTOFF_LONG = 85.0
_SHORT_NAME = 4
_TOKEN = re.compile(r"\w+")


@dataclass(frozen=True)
class Gazetteer:
    people: Mapping[str, int]
    places: Mapping[str, int]
    document_types: Mapping[str, str]
    relations: Mapping[str, int]


def _label_key(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", folded).strip()


def _people(conn: sqlcipher3.Connection) -> dict[str, int]:
    people: dict[str, int] = {}
    for row in conn.execute(load_sql("internal/select_gazetteer_people.sql")):
        label = _label_key(str(row[1]))
        if label:
            people[label] = int(row[0])
    return people


def _places(conn: sqlcipher3.Connection) -> dict[str, int]:
    places: dict[str, int] = {}
    for row in conn.execute(load_sql("internal/select_gazetteer_places.sql")):
        label = _label_key(str(row[1]))
        if label:
            places[label] = int(row[0])
    return places


def _person_id(subject: str) -> int | None:
    prefix, _, value = subject.partition(":")
    if prefix != "person" or not value.isdigit():
        return None
    return int(value)


def _relations(conn: sqlcipher3.Connection) -> dict[str, int]:
    person_by_relation: dict[str, int] = {}
    for subject, obj in conn.execute(load_sql("internal/select_relation_person_facts.sql")):
        person_id = _person_id(str(subject))
        relation = str(obj).removeprefix("relation:")
        if person_id is not None:
            person_by_relation[relation] = person_id
    return {
        word: person_by_relation[name]
        for word, name in _RELATION_WORDS.items()
        if name in person_by_relation
    }


def build_gazetteer(conn: sqlcipher3.Connection) -> Gazetteer:
    return Gazetteer(
        people=_people(conn),
        places=_places(conn),
        document_types=dict(_DOCUMENT_TYPES),
        relations=_relations(conn),
    )


@dataclass(frozen=True)
class _Entry:
    kind: SlotKind
    id: int | str
    label: str


def _entries(gazetteer: Gazetteer) -> list[_Entry]:
    entries: list[_Entry] = []
    for label, person_id in gazetteer.people.items():
        entries.append(_Entry("person", person_id, label))
    for label, person_id in gazetteer.relations.items():
        entries.append(_Entry("person", person_id, label))
    for label, place_id in gazetteer.places.items():
        entries.append(_Entry("place", place_id, label))
    for label, type_name in gazetteer.document_types.items():
        entries.append(_Entry("document_type", type_name, label))
    return entries


def _cutoff(label: str) -> float:
    return _CUTOFF_SHORT if len(label) <= _SHORT_NAME else _CUTOFF_LONG


def _candidates(span: str, entries: list[_Entry]) -> list[Slot]:
    best: dict[tuple[SlotKind, int | str], float] = {}
    for entry in entries:
        score = float(fuzz.ratio(span, entry.label))
        if score < _cutoff(entry.label):
            continue
        key = (entry.kind, entry.id)
        if key not in best or score > best[key]:
            best[key] = score
    slots = [Slot(kind, entity_id, span, score) for (kind, entity_id), score in best.items()]
    slots.sort(key=lambda slot: slot.score, reverse=True)
    return slots


def _match_at(
    tokens: list[str], index: int, entries: list[_Entry]
) -> tuple[int, list[Slot]] | None:
    for size in (3, 2, 1):
        if index + size > len(tokens):
            continue
        candidates = _candidates(" ".join(tokens[index : index + size]), entries)
        if candidates:
            return size, candidates
    return None


_AMBIGUITY_MARGIN = 5.0


def _place(
    candidates: list[Slot],
    people: list[Slot],
    places: list[Slot],
    documents: list[Slot],
    ambiguous: list[Slot],
) -> None:
    top = candidates[0]
    if len(candidates) > 1 and top.score - candidates[1].score <= _AMBIGUITY_MARGIN:
        ambiguous.extend(slot for slot in candidates if top.score - slot.score <= _AMBIGUITY_MARGIN)
        return
    if top.kind == "person":
        people.append(top)
    elif top.kind == "place":
        places.append(top)
    else:
        documents.append(top)


def extract_slots(text: str, gazetteer: Gazetteer) -> Slots:
    tokens = _TOKEN.findall(text.lower())
    entries = _entries(gazetteer)
    people: list[Slot] = []
    places: list[Slot] = []
    documents: list[Slot] = []
    ambiguous: list[Slot] = []
    covered = [False] * len(tokens)
    index = 0
    while index < len(tokens):
        match = _match_at(tokens, index, entries)
        if match is None:
            index += 1
            continue
        size, candidates = match
        _place(candidates, people, places, documents, ambiguous)
        for offset in range(size):
            covered[index + offset] = True
        index += size
    leftover = " ".join(token for token, taken in zip(tokens, covered, strict=True) if not taken)
    return Slots(
        people=tuple(people),
        places=tuple(places),
        document_types=tuple(documents),
        ambiguous=tuple(ambiguous),
        leftover=leftover,
    )
