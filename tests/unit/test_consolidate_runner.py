from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore

from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.memory.consolidate import Step, run_steps


@pytest.fixture
def writer(tmp_path: Path) -> Iterator[Writer]:
    path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(path, SQL_DIR / "schema", store)
    assert store.key is not None
    with Writer(path, store.key) as active:
        yield active


def mark(name: str, fail: bool = False) -> Step:
    """A step that writes one `settings`-like marker row, so a kept step can be seen."""

    def run(conn: sqlcipher3.Connection) -> int:
        conn.execute("create table if not exists marks (name text)")
        conn.execute("insert into marks values (?)", (name,))
        if fail:
            raise ValueError("boom")
        return 1

    return Step(name, run)


def marks(writer: Writer) -> list[str]:
    def read(conn: sqlcipher3.Connection) -> list[str]:
        return [r[0] for r in conn.execute("select name from marks order by rowid")]

    return writer.submit(read).result()


def test_steps_run_in_order_when_all_succeed(writer: Writer) -> None:
    result = run_steps(writer, [mark("a"), mark("b"), mark("c")])

    assert marks(writer) == ["a", "b", "c"]
    assert list(result.counts) == ["a", "b", "c"]
    assert result.failed is None


def test_runner_stops_at_first_failed_step_and_keeps_earlier_steps(writer: Writer) -> None:
    result = run_steps(writer, [mark("a"), mark("b", fail=True), mark("c")])

    assert marks(writer) == ["a"]  # b rolled back, c never ran, a stays
    assert result.failed == "b"
    assert isinstance(result.error, ValueError)
    assert list(result.counts) == ["a"]


def test_rerun_writes_zero_rows_when_input_is_unchanged(writer: Writer) -> None:
    from tests.unit.test_consolidate import PARAMS
    from tests.unit.test_facts_documents import add_document, add_self

    from pixelpal.memory.consolidate import consolidate

    def seed(conn: sqlcipher3.Connection) -> None:
        add_self(conn)
        add_document(conn, "aadhaar")

    def counts(conn: sqlcipher3.Connection) -> tuple[int, int, int]:
        sql = "select (select count(*) from facts), (select count(*) from derivations),"
        sql += " (select count(*) from lineage)"
        return tuple(conn.execute(sql).fetchone())  # type: ignore[return-value]

    writer.submit(seed).result()
    first = consolidate(writer, PARAMS)
    before = writer.submit(counts).result()

    second = consolidate(writer, PARAMS)

    assert before[0] == 1 and first.facts == 1
    assert writer.submit(counts).result() == before
    assert second.facts == 0


def test_original_error_raised_with_step_name_when_a_fact_step_fails(writer: Writer) -> None:
    from tests.unit.test_consolidate import PARAMS
    from tests.unit.test_facts_documents import add_document, add_self

    from pixelpal.memory.consolidate import consolidate

    def break_facts(conn: sqlcipher3.Connection) -> None:
        add_self(conn)
        add_document(conn, "aadhaar")
        conn.execute("drop table facts")

    writer.submit(break_facts).result()

    with pytest.raises(sqlcipher3.Error) as caught:
        consolidate(writer, PARAMS)

    assert any("facts_documents" in note for note in caught.value.__notes__)


def test_fact_steps_run_after_the_people_step_in_the_documented_order() -> None:
    from datetime import UTC, datetime

    from pixelpal.memory.consolidate import _fact_steps

    names = [step.name for step in _fact_steps(datetime(2026, 12, 13, tzinfo=UTC))]

    assert names == ["facts_documents", "facts_episodes"]
