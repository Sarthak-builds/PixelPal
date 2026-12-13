"""Intent runners: find_photos. Filled by its own ticket; see spec 07."""

from collections.abc import Callable

import sqlcipher3

from pixelpal.query.types import PlanResult, Slots

Runner = Callable[[sqlcipher3.Connection, Slots], PlanResult]

RUNNERS: dict[str, Runner] = {}
