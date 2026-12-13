"""Predicate registry (ADR 0013). Code, not a table: git versions it and tests import it.

A predicate fixes how many live objects a subject may have and how much support a fact needs.
"""

from dataclasses import dataclass
from enum import StrEnum


class Cardinality(StrEnum):
    ONE = "one"
    MANY = "many"


@dataclass(frozen=True)
class Predicate:
    name: str
    cardinality: Cardinality
    min_support: int


RELATION_TO_SELF = "relation_to_self"
COMPANION_OF = "companion_of"
VISITS = "visits"
HOME_AREA = "home_area"
LIVES_IN = "lives_in"

# Start value from architecture.md section 7.4; no measurement yet.
MIN_CONFIDENCE = 0.5

# Detection confidence a non-Aadhaar document needs before it makes a `holds_*` fact. Aadhaar needs
# none: a document entity exists only for a Verhoeff-valid number. Start value; no measurement yet.
HOLDS_MIN_CONFIDENCE = 0.9

# One `holds_*` predicate per document type: a person holds at most one document of a type.
HOLDS_PREDICATES: dict[str, str] = {
    "aadhaar": "holds_aadhaar",
    "pan": "holds_pan",
    "passport": "holds_passport",
    "driving_licence": "holds_dl",
}

PREDICATES: dict[str, Predicate] = {
    RELATION_TO_SELF: Predicate(RELATION_TO_SELF, Cardinality.ONE, min_support=1),
    COMPANION_OF: Predicate(COMPANION_OF, Cardinality.MANY, min_support=3),  # on >= 2 days too
    VISITS: Predicate(VISITS, Cardinality.MANY, min_support=2),
    HOME_AREA: Predicate(HOME_AREA, Cardinality.ONE, min_support=5),
    LIVES_IN: Predicate(LIVES_IN, Cardinality.ONE, min_support=1),
    **{name: Predicate(name, Cardinality.ONE, min_support=1) for name in HOLDS_PREDICATES.values()},
}
