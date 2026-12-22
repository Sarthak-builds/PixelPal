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
# A name follows one of these cue words (English only; Hinglish "ke saath" and "mein" put the
# name BEFORE the cue and are not handled).
_NAME_CUES = frozenset(["to", "at", "with", "meet", "met", "visit", "visited", "near", "in"])
# Words that never start or continue a name: month, weekday, filler, pronoun, time word.
_NOT_NAME = frozenset(
    [
        "the",
        "a",
        "an",
        "my",
        "our",
        "your",
        "his",
        "her",
        "their",
        "me",
        "us",
        "you",
        "him",
        "them",
        "it",
        "i",
        "we",
        "and",
        "or",
        "of",
        "on",
        "in",
        "at",
        "to",
        "with",
        "for",
        "from",
        "since",
        "before",
        "after",
        "during",
        "last",
        "this",
        "next",
        "ago",
        "today",
        "tomorrow",
        "yesterday",
        "week",
        "weekend",
        "month",
        "year",
        "day",
        "days",
        "time",
        "times",
        "friends",
        "friend",
        "family",
        "everyone",
        "someone",
        "anyone",
        "people",
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    ]
)


@dataclass(frozen=True)
class Gazetteer:
    people: Mapping[str, int]
    places: Mapping[str, int]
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
    candidates: list[Slot], people: list[Slot], places: list[Slot], ambiguous: list[Slot]
) -> None:
    top = candidates[0]
    if len(candidates) > 1 and top.score - candidates[1].score <= _AMBIGUITY_MARGIN:
        ambiguous.extend(slot for slot in candidates if top.score - slot.score <= _AMBIGUITY_MARGIN)
        return
    if top.kind == "person":
        people.append(top)
    else:
        places.append(top)


def _unresolved(tokens: list[str], covered: list[bool]) -> str:
    """Names the gazetteer did not know: the run of words right after a name cue.

    A run starts at a word that follows a cue, is not matched by a slot, and is not a month,
    weekday, number or filler. It goes on while the next words pass the same test. Limits:
    English cues only; a name after no cue (or a cue-less Hinglish name) is not found, so a
    count question about it ends as a true zero, not as a decline.
    """
    names: list[str] = []
    run: list[str] = []
    for index, token in enumerate(tokens):
        is_word = not covered[index] and token not in _NOT_NAME and not token.isdigit()
        if is_word and (run or (index > 0 and tokens[index - 1] in _NAME_CUES)):
            run.append(token)
            continue
        if run:
            names.append(" ".join(run))
            run = []
    if run:
        names.append(" ".join(run))
    return " ".join(names)


def extract_slots(text: str, gazetteer: Gazetteer) -> Slots:
    tokens = _TOKEN.findall(text.lower())
    entries = _entries(gazetteer)
    people: list[Slot] = []
    places: list[Slot] = []
    ambiguous: list[Slot] = []
    covered = [False] * len(tokens)
    index = 0
    while index < len(tokens):
        match = _match_at(tokens, index, entries)
        if match is None:
            index += 1
            continue
        size, candidates = match
        _place(candidates, people, places, ambiguous)
        for offset in range(size):
            covered[index + offset] = True
        index += size
    leftover = " ".join(token for token, taken in zip(tokens, covered, strict=True) if not taken)
    return Slots(
        people=tuple(people),
        places=tuple(places),
        ambiguous=tuple(ambiguous),
        leftover=leftover,
        unresolved=_unresolved(tokens, covered),
    )
