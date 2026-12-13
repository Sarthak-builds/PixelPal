from pathlib import Path

import pytest
import sqlcipher3
import typer
from conftest import FakeKeyStore
from typer.testing import CliRunner

from pixelpal.cli import make_app
from pixelpal.db.connection import open_encrypted

pytestmark = pytest.mark.usefixtures("fast_scrypt")

NOW = "2026-12-13T12:00:00Z"
Setup = tuple[typer.Typer, Path, FakeKeyStore]


@pytest.fixture
def setup(tmp_path: Path, key_store: FakeKeyStore) -> Setup:
    app = make_app(lambda: key_store)
    assert CliRunner().invoke(app, ["init"]).exit_code == 0
    return app, tmp_path / "PixelPal" / "pixelpal.db", key_store


def seed_fact(path: Path, key_store: FakeKeyStore, tier: str) -> None:
    assert key_store.key is not None
    conn: sqlcipher3.Connection = open_encrypted(path, key_store.key)
    try:
        conn.execute(
            "insert into facts (fact_key, subject, predicate, object, valid_from, recorded_at,"
            " support_count, confidence, trust_tier)"
            " values ('k', 'person:self', 'visits', 'place:1', ?, ?, 2, 0.9, ?)",
            (NOW, NOW, tier),
        )
        conn.commit()
    finally:
        conn.close()


def correction_ops(path: Path, key_store: FakeKeyStore) -> list[str]:
    assert key_store.key is not None
    conn: sqlcipher3.Connection = open_encrypted(path, key_store.key)
    try:
        return [r[0] for r in conn.execute("select op from corrections order by id")]
    finally:
        conn.close()


def test_reject_fact_saves_correction_when_fact_id_exists(setup: Setup) -> None:
    app, path, key_store = setup
    seed_fact(path, key_store, "deterministic")

    result = CliRunner().invoke(app, ["correct", "reject-fact", "1"])

    assert result.exit_code == 0
    assert correction_ops(path, key_store) == ["reject_fact"]


def test_fact_correction_exits_one_when_fact_id_unknown(setup: Setup) -> None:
    app, path, key_store = setup

    result = CliRunner().invoke(app, ["correct", "reject-fact", "99"])

    assert result.exit_code == 1
    assert "fact 99 does not exist" in result.output
    assert correction_ops(path, key_store) == []


def test_retract_fact_exits_one_and_names_reject_when_fact_derived(setup: Setup) -> None:
    app, path, key_store = setup
    seed_fact(path, key_store, "deterministic")

    result = CliRunner().invoke(app, ["correct", "retract-fact", "1"])

    assert result.exit_code == 1
    assert "reject" in result.output
    assert correction_ops(path, key_store) == []


def seed_person(path: Path, key_store: FakeKeyStore, merged_into: int | None = None) -> None:
    assert key_store.key is not None
    conn: sqlcipher3.Connection = open_encrypted(path, key_store.key)
    try:
        conn.execute(
            "insert into persons (visible, origin, recorded_at, merged_into)"
            " values (1, 'user', ?, ?)",
            (NOW, merged_into),
        )
        conn.commit()
    finally:
        conn.close()


def seed_place(path: Path, key_store: FakeKeyStore) -> None:
    assert key_store.key is not None
    conn: sqlcipher3.Connection = open_encrypted(path, key_store.key)
    try:
        conn.execute(
            "insert into places (kind, name, trust_tier, created_at_utc)"
            " values ('area', 'Home', 'user', ?)",
            (NOW,),
        )
        conn.commit()
    finally:
        conn.close()


def stored_facts(path: Path, key_store: FakeKeyStore) -> list[tuple[str, str, str, str]]:
    assert key_store.key is not None
    conn: sqlcipher3.Connection = open_encrypted(path, key_store.key)
    try:
        rows = conn.execute("select subject, predicate, object, trust_tier from facts")
        return [(r[0], r[1], r[2], r[3]) for r in rows]
    finally:
        conn.close()


def test_state_saves_correction_and_fact_when_input_valid(setup: Setup) -> None:
    app, path, key_store = setup
    seed_person(path, key_store)

    result = CliRunner().invoke(app, ["correct", "state", "relation_to_self", "1", "mother"])

    assert result.exit_code == 0
    assert correction_ops(path, key_store) == ["state_fact"]
    assert stored_facts(path, key_store) == [
        ("person:1", "relation_to_self", "relation:mother", "user")
    ]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["relation_to_self", "1", "nemesis"], "not a relation"),
        (["visits", "1", "mother"], "not a predicate"),
        (["relation_to_self", "99", "mother"], "person 99 does not exist"),
        (["relation_to_self", "2", "mother"], "merged into person 1"),
    ],
)
def test_state_exits_one_when_input_invalid(setup: Setup, args: list[str], message: str) -> None:
    app, path, key_store = setup
    seed_person(path, key_store)
    seed_person(path, key_store, merged_into=1)

    result = CliRunner().invoke(app, ["correct", "state", *args])

    assert result.exit_code == 1
    assert message in result.output
    assert correction_ops(path, key_store) == []


def test_state_fact_can_be_retracted_when_user_fact(setup: Setup) -> None:
    app, path, key_store = setup
    seed_person(path, key_store)
    CliRunner().invoke(app, ["correct", "state", "relation_to_self", "1", "mother"])

    result = CliRunner().invoke(app, ["correct", "retract-fact", "1"])

    assert result.exit_code == 0
    assert correction_ops(path, key_store) == ["state_fact", "retract_fact"]


def test_state_lives_in_saves_place_fact_when_place_exists(setup: Setup) -> None:
    app, path, key_store = setup
    seed_person(path, key_store)
    seed_place(path, key_store)

    result = CliRunner().invoke(app, ["correct", "state", "lives_in", "1", "1"])

    assert result.exit_code == 0
    assert correction_ops(path, key_store) == ["state_fact"]
    assert stored_facts(path, key_store) == [("person:1", "lives_in", "place:1", "user")]


def test_state_lives_in_exits_one_when_place_unknown(setup: Setup) -> None:
    app, path, key_store = setup
    seed_person(path, key_store)

    result = CliRunner().invoke(app, ["correct", "state", "lives_in", "1", "99"])

    assert result.exit_code == 1
    assert "place 99 does not exist" in result.output
    assert correction_ops(path, key_store) == []
