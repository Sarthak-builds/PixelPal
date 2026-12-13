"""Run the fixed SQL of one intent (ADR 0014). One versioned SQL file per intent in `sql/queries/`.

Each intent module fills its own `RUNNERS` dict, so tickets never edit the same lines here.
A runner takes the connection and the slots and returns a `PlanResult`.
"""

from collections.abc import Callable

import sqlcipher3

from pixelpal.query import intents_episodes, intents_graph, intents_photos
from pixelpal.query.types import PlanResult, Slots

Runner = Callable[[sqlcipher3.Connection, Slots], PlanResult]

RUNNERS: dict[str, Runner] = {
    **intents_episodes.RUNNERS,
    **intents_graph.RUNNERS,
    **intents_photos.RUNNERS,
}


def run_intent(conn: sqlcipher3.Connection, intent: str, slots: Slots) -> PlanResult:
    """Rows for the intent. An intent with no runner (out_of_scope) gives an empty result."""
    runner = RUNNERS.get(intent)
    return PlanResult() if runner is None else runner(conn, slots)
