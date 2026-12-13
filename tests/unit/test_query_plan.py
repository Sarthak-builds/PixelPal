import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.query.plan import run_intent
from pixelpal.query.types import PlanResult, Slots


def test_intent_without_runner_gives_empty_result() -> None:
    conn: sqlcipher3.Connection = connect_memory()

    assert run_intent(conn, "out_of_scope", Slots()) == PlanResult()
