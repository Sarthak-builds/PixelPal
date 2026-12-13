from datetime import UTC, datetime, timedelta

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.facts import FactDraft, current_facts, facts_as_known, upsert_fact
from pixelpal.memory.predicates import Cardinality, Predicate

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
DAY = timedelta(days=1)

# A fake registry keeps the tests free of the real predicate gates.
MANY = Predicate("visits", Cardinality.MANY, min_support=2)
ONE = Predicate("home_area", Cardinality.ONE, min_support=1)
REGISTRY = {p.name: p for p in (MANY, ONE)}


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def draft(
    predicate: str = "visits",
    obj: str = "place:1",
    *,
    valid_from: datetime = NOW,
    valid_to: datetime | None = None,
    support: int = 2,
    confidence: float = 0.9,
) -> FactDraft:
    return FactDraft(
        subject="person:self",
        predicate=predicate,
        object=obj,
        valid_from=valid_from,
        valid_to=valid_to,
        support_count=support,
        confidence=confidence,
        trust_tier="deterministic",
    )


def test_upsert_extends_valid_to_when_same_fact_key(conn: sqlcipher3.Connection) -> None:
    first = upsert_fact(conn, draft(valid_to=NOW + DAY), REGISTRY, now=NOW)
    second = upsert_fact(conn, draft(valid_to=NOW + 3 * DAY, support=3), REGISTRY, now=NOW)

    row = conn.execute("select support_count, valid_to from facts").fetchall()
    assert first is not None and first == second
    assert row == [(3, "2026-12-16T12:00:00Z")]  # support is the new total, not a sum


def test_upsert_keeps_support_when_new_total_is_lower(conn: sqlcipher3.Connection) -> None:
    upsert_fact(conn, draft(support=4), REGISTRY, now=NOW)
    upsert_fact(conn, draft(support=2), REGISTRY, now=NOW)

    assert conn.execute("select support_count from facts").fetchall() == [(4,)]


def test_one_predicate_closes_older_fact(conn: sqlcipher3.Connection) -> None:
    later = NOW + 10 * DAY
    old = upsert_fact(conn, draft("home_area", "place:1", support=1), REGISTRY, now=NOW)
    new = upsert_fact(
        conn, draft("home_area", "place:2", valid_from=later, support=1), REGISTRY, now=later
    )

    rows = conn.execute(
        "select id, valid_to, expired_at, superseded_by from facts order by id"
    ).fetchall()
    assert rows == [
        (old, "2026-12-23T12:00:00Z", "2026-12-23T12:00:00Z", new),
        (new, None, None, None),
    ]


def test_current_read_excludes_expired(conn: sqlcipher3.Connection) -> None:
    later = NOW + 10 * DAY
    upsert_fact(conn, draft("home_area", "place:1", support=1), REGISTRY, now=NOW)
    upsert_fact(
        conn, draft("home_area", "place:2", valid_from=later, support=1), REGISTRY, now=later
    )
    upsert_fact(conn, draft(valid_to=NOW + DAY), REGISTRY, now=NOW)

    facts = current_facts(conn, at=later + DAY)

    assert sorted(f.object for f in facts) == ["place:2"]


def test_as_known_read_returns_old_view(conn: sqlcipher3.Connection) -> None:
    later = NOW + 10 * DAY
    upsert_fact(conn, draft("home_area", "place:1", support=1), REGISTRY, now=NOW)
    upsert_fact(
        conn, draft("home_area", "place:2", valid_from=later, support=1), REGISTRY, now=later
    )

    then = facts_as_known(conn, known_at=NOW + DAY, valid_at=NOW + 15 * DAY)
    now = facts_as_known(conn, known_at=later + DAY, valid_at=NOW + 15 * DAY)

    assert [f.object for f in then] == ["place:1"]
    assert [f.object for f in now] == ["place:2"]


def test_fact_below_gate_not_committed_when_support_too_low(conn: sqlcipher3.Connection) -> None:
    result = upsert_fact(conn, draft(support=1), REGISTRY, now=NOW)

    assert result is None
    assert conn.execute("select count(*) from facts").fetchone() == (0,)


def test_fact_below_gate_not_committed_when_confidence_under_half(
    conn: sqlcipher3.Connection,
) -> None:
    result = upsert_fact(conn, draft(confidence=0.49), REGISTRY, now=NOW)

    assert result is None
    assert conn.execute("select count(*) from facts").fetchone() == (0,)


def test_unknown_predicate_refused_when_not_in_registry(conn: sqlcipher3.Connection) -> None:
    result = upsert_fact(conn, draft("invented_predicate"), REGISTRY, now=NOW)

    assert result is None
    assert conn.execute("select count(*) from facts").fetchone() == (0,)
