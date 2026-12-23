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


# Start value from architecture.md section 7.4; no measurement yet.
MIN_CONFIDENCE = 0.5

PREDICATES: dict[str, Predicate] = {}
