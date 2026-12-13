"""Trips in the database: the consolidation step after episodes and home (ticket 5.8, ADR 0018)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore
from tests.unit.test_episodes_persist import ASSIGN, add_photo
from tests.unit.test_home_review import seed_nights

from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.memory.consolidate import ConsolidateParams, consolidate
from pixelpal.memory.review import answer_item, open_items

PARAMS = ConsolidateParams(assign=ASSIGN, merge_dist=0.5)
FAR = (20.0, 77.25)  # fake point, about 830 km from the fake home
TRIP_DAY = datetime(2026, 5, 20, 9, 0, tzinfo=UTC)


def seed_far_day(conn: sqlcipher3.Connection, prefix: str, day: int) -> None:
    for shot in range(3):
        at = TRIP_DAY + timedelta(days=day, minutes=shot)
        add_photo(conn, f"{prefix}{shot}", at, point=(FAR[0] + 0.00001 * shot, FAR[1]))


@pytest.fixture
def writer(tmp_path: Path) -> Iterator[Writer]:
    db_path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    with Writer(db_path, store.key) as w:

        def seed(c: sqlcipher3.Connection) -> None:
            seed_nights(c)
            seed_far_day(c, "f0_", 0)
            seed_far_day(c, "f1_", 1)

        w.submit(seed).result()
        yield w


def answer_home(writer: Writer, *, yes: bool) -> None:
    consolidate(writer, PARAMS)
    items = writer.submit(lambda c: open_items(c)).result()
    answer_item(writer, next(i for i in items if i.kind == "home"), yes=yes)


def rows(writer: Writer, sql: str) -> list[tuple[object, ...]]:
    return writer.submit(lambda c: [tuple(r) for r in c.execute(sql).fetchall()]).result()


def trips(writer: Writer) -> list[tuple[object, ...]]:
    return rows(writer, "select * from trips order by id")


def links(writer: Writer) -> list[tuple[object, ...]]:
    return rows(writer, "select * from trip_episodes order by trip_id, episode_id")


def test_trips_written_when_home_confirmed_and_far_episodes(writer: Writer) -> None:
    answer_home(writer, yes=True)

    report = consolidate(writer, PARAMS)

    assert report.trips == 1
    (trip,) = rows(writer, "select episode_count, trust_tier, title from trips")
    assert trip[0] == 2 and trip[1] == "deterministic" and "May 2026" in str(trip[2])
    assert len(links(writer)) == 2


def test_no_trips_when_home_is_not_confirmed(writer: Writer) -> None:
    report = consolidate(writer, PARAMS)

    assert report.trips == 0
    assert trips(writer) == [] and links(writer) == []


def test_derived_trips_cleared_when_home_rejected(writer: Writer) -> None:
    answer_home(writer, yes=True)
    consolidate(writer, PARAMS)
    assert len(trips(writer)) == 1

    writer.submit(
        lambda c: c.execute(
            "insert into corrections (op, payload, created_at) select 'reject_home', payload,"
            " created_at from corrections where op = 'confirm_home'"
        )
    ).result()
    report = consolidate(writer, PARAMS)

    assert report.trips == 0
    assert trips(writer) == [] and links(writer) == []


def test_consolidate_gives_same_trips_when_run_twice(writer: Writer) -> None:
    answer_home(writer, yes=True)
    consolidate(writer, PARAMS)
    first = (trips(writer), links(writer))

    consolidate(writer, PARAMS)

    assert (trips(writer), links(writer)) == first


def test_trip_id_kept_when_episode_added(writer: Writer) -> None:
    answer_home(writer, yes=True)
    consolidate(writer, PARAMS)
    before = rows(writer, "select id from trips")

    writer.submit(lambda c: seed_far_day(c, "f2_", 2)).result()
    consolidate(writer, PARAMS)

    assert rows(writer, "select id from trips") == before
    assert rows(writer, "select episode_count from trips") == [(3,)]


def test_trips_rewritten_in_one_transaction_when_consolidate_runs(writer: Writer) -> None:
    answer_home(writer, yes=True)
    consolidate(writer, PARAMS)
    before = (trips(writer), links(writer))

    def break_and_add(c: sqlcipher3.Connection) -> None:
        seed_far_day(c, "f2_", 2)
        c.execute(
            "create trigger boom before insert on trip_episodes"
            " begin select raise(abort, 'boom'); end"
        )

    writer.submit(break_and_add).result()
    with pytest.raises(sqlcipher3.Error, match="boom"):
        consolidate(writer, PARAMS)

    assert (trips(writer), links(writer)) == before
