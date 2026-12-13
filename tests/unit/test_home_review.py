"""Home proposal as a review item, its answers, and the only read of home (ticket 5.7)."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlcipher3
from conftest import FakeKeyStore
from tests.unit.test_episodes_persist import ASSIGN, add_photo

from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.memory.consolidate import ConsolidateParams, consolidate
from pixelpal.memory.corrections import replay_corrections
from pixelpal.memory.home_persist import confirmed_home
from pixelpal.memory.review import ReviewItem, answer_item, card, open_items
from pixelpal.memory.trips import HomeCentre

PARAMS = ConsolidateParams(assign=ASSIGN, merge_dist=0.5)
FIRST_NIGHT = datetime(2026, 5, 1, 17, 0, tzinfo=UTC)  # 22:30 in Asia/Kolkata
HOME_LAT, HOME_LON = 12.5, 77.25  # fake


def seed_nights(conn: sqlcipher3.Connection, nights: int = 6) -> None:
    for night in range(nights):
        for shot in range(2):
            at = FIRST_NIGHT + timedelta(days=night, minutes=shot)
            point = (HOME_LAT + 0.00001 * shot, HOME_LON)
            add_photo(conn, f"n{night}s{shot}", at, point=point)


@pytest.fixture
def writer(tmp_path: Path) -> Iterator[Writer]:
    db_path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    with Writer(db_path, store.key) as w:
        w.submit(seed_nights).result()
        yield w


def run(writer: Writer) -> None:
    consolidate(writer, PARAMS)


def home_items(writer: Writer) -> list[ReviewItem]:
    items = writer.submit(lambda c: open_items(c)).result()
    return [i for i in items if i.kind == "home"]


def read_home(writer: Writer) -> HomeCentre | None:
    return writer.submit(confirmed_home).result()


def test_review_card_opened_once_when_home_found(writer: Writer) -> None:
    run(writer)

    items = home_items(writer)

    assert len(items) == 1
    assert items[0].payload["distinct_nights"] == 6
    assert items[0].payload["photo_count"] == 12


def test_home_unused_when_not_confirmed(writer: Writer) -> None:
    run(writer)

    assert read_home(writer) is None


def test_confirmed_home_readable_when_owner_confirms(writer: Writer) -> None:
    run(writer)

    answer_item(writer, home_items(writer)[0], yes=True)

    home = read_home(writer)
    assert home is not None
    assert home.lat == pytest.approx(HOME_LAT, abs=0.001)
    assert home.lon == pytest.approx(HOME_LON, abs=0.001)
    replay_corrections(writer)  # replay in id order changes nothing
    assert read_home(writer) == home


def test_same_proposal_blocked_when_owner_rejects_home(writer: Writer) -> None:
    run(writer)

    answer_item(writer, home_items(writer)[0], yes=False)
    run(writer)

    assert home_items(writer) == []
    assert read_home(writer) is None
    ops = writer.submit(
        lambda c: [r[0] for r in c.execute("select op from corrections order by id")]
    ).result()
    assert ops == ["reject_home"]
    count = writer.submit(
        lambda c: c.execute("select count(*) from review_items where kind = 'home'").fetchone()[0]
    ).result()
    assert count == 1


def test_card_text_has_no_coordinates_when_home_card_is_opened(writer: Writer) -> None:
    run(writer)

    text = card(home_items(writer)[0])

    assert "6" in text and "12" in text
    assert "12.5" not in text and "77.25" not in text


def test_one_card_opened_when_consolidate_runs_twice(writer: Writer) -> None:
    run(writer)
    run(writer)

    assert len(home_items(writer)) == 1
    total = writer.submit(
        lambda c: c.execute("select count(*) from review_items where kind = 'home'").fetchone()[0]
    ).result()
    assert total == 1


def test_no_card_when_nights_are_too_few(writer: Writer) -> None:
    writer.submit(lambda c: c.execute("delete from photos where content_hash >= 'n2'")).result()

    run(writer)

    assert home_items(writer) == []


def test_payload_is_valid_json_when_home_card_is_opened(writer: Writer) -> None:
    run(writer)

    raw = writer.submit(
        lambda c: c.execute("select payload from review_items where kind = 'home'").fetchone()[0]
    ).result()
    assert json.loads(raw)["key"]
