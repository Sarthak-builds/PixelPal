"""Intent runners: who_with, last_seen_person, count_events, where_was_i, timeline. Filled by its own ticket; see spec 07."""

from collections.abc import Callable

import sqlcipher3

from pixelpal.query.types import PlanResult, Slots

Runner = Callable[[sqlcipher3.Connection, Slots], PlanResult]

RUNNERS: dict[str, Runner] = {}
