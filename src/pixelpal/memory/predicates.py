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

PREDICATES: dict[str, Predicate] = {
    RELATION_TO_SELF: Predicate(RELATION_TO_SELF, Cardinality.ONE, min_support=1),
    COMPANION_OF: Predicate(COMPANION_OF, Cardinality.MANY, min_support=3),  # on >= 2 days too
    VISITS: Predicate(VISITS, Cardinality.MANY, min_support=2),
    HOME_AREA: Predicate(HOME_AREA, Cardinality.ONE, min_support=5),
    LIVES_IN: Predicate(LIVES_IN, Cardinality.ONE, min_support=1),
}
