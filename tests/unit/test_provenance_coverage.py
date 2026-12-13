# ruff: noqa: F811 - the conn fixture is imported and used by name
import sqlcipher3
from tests.unit.test_forget import conn, derive, seed_fact  # noqa: F401

from pixelpal.doctor import check_provenance
from pixelpal.memory.derivations import add_lineage
from pixelpal.memory.provenance import uncovered_facts


def test_coverage_is_full_when_every_derived_fact_has_lineage_to_a_photo(
    conn: sqlcipher3.Connection,
) -> None:
    seed_fact(conn, 1, [("photo", "h1")])  # direct
    seed_fact(conn, 2, [("episode", "7")])  # through an episode
    add_lineage(conn, derive(conn, "episodes"), ("episode", "7"), [("photo", "h2")])

    assert uncovered_facts(conn) == []


def test_fact_listed_when_its_lineage_never_reaches_a_photo(conn: sqlcipher3.Connection) -> None:
    seed_fact(conn, 1, [("photo", "h1")])
    seed_fact(conn, 2, [("episode", "7")])  # episode 7 has no lineage: a gap
    seed_fact(conn, 3, [])  # no lineage at all

    assert uncovered_facts(conn) == [2, 3]


def test_owner_facts_and_expired_facts_are_not_counted(conn: sqlcipher3.Connection) -> None:
    seed_fact(conn, 1, [])
    seed_fact(conn, 2, [])
    conn.execute("update facts set trust_tier = 'user' where id = 1")  # the owner said it
    conn.execute("update facts set expired_at = '2026-12-13T12:00:00Z' where id = 2")

    assert uncovered_facts(conn) == []


def test_doctor_fails_when_a_fact_has_no_photo_evidence(conn: sqlcipher3.Connection) -> None:
    seed_fact(conn, 1, [("photo", "h1")])
    seed_fact(conn, 2, [])

    result = check_provenance(conn)

    assert not result.ok
    assert result.detail == "1 of 2 derived facts have no photo evidence"


def test_doctor_passes_when_no_facts_exist(conn: sqlcipher3.Connection) -> None:
    assert check_provenance(conn).ok
