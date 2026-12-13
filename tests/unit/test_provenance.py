from datetime import UTC, datetime

import pytest
import sqlcipher3
from tests.unit.test_fts import connect_memory

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.derivations import add_lineage, record_derivation
from pixelpal.memory.provenance import MAX_DEPTH, NodeInfo, ProvenanceNode, explain

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


class FakeInfo:
    def __init__(self, table: dict[tuple[str, str], NodeInfo] | None = None) -> None:
        self.table = table or {}

    def __call__(self, kind: str, id_: str) -> NodeInfo | None:
        return self.table.get((kind, id_))


@pytest.fixture
def conn() -> sqlcipher3.Connection:
    connection = connect_memory()
    migrate(connection, SQL_DIR / "schema")
    return connection


def link(
    conn: sqlcipher3.Connection,
    step: str,
    output: tuple[str, str],
    inputs: list[tuple[str, str]],
) -> None:
    derivation_id = record_derivation(conn, step, "1", {}, f"{step}-{output}", now=NOW)
    assert derivation_id is not None
    add_lineage(conn, derivation_id, output, inputs)


def leaves(node: ProvenanceNode) -> list[ProvenanceNode]:
    if not node.children:
        return [node]
    return [leaf for child in node.children for leaf in leaves(child)]


def test_explain_reaches_photo_hash_when_lineage_complete(conn: sqlcipher3.Connection) -> None:
    link(conn, "facts", ("fact", "1"), [("episode", "7")])
    link(conn, "episodes", ("episode", "7"), [("photo", "h1"), ("photo", "h2")])

    tree = explain(conn, "fact", "1")

    assert (tree.root.kind, tree.root.id, tree.root.process) == ("fact", "1", "facts")
    assert [(n.kind, n.id) for n in leaves(tree.root)] == [("photo", "h1"), ("photo", "h2")]
    assert not any(n.gap for n in leaves(tree.root))
    episode = tree.root.children[0]
    assert (episode.process, episode.version) == ("episodes", "1")


def test_explain_marks_gap_when_link_missing(conn: sqlcipher3.Connection) -> None:
    link(conn, "facts", ("fact", "1"), [("episode", "7"), ("episode", "8")])
    link(conn, "episodes", ("episode", "7"), [("photo", "h1")])

    tree = explain(conn, "fact", "1")

    present, missing = tree.root.children
    assert not present.gap
    assert (missing.kind, missing.id, missing.gap) == ("episode", "8", True)
    assert explain(conn, "fact", "nope").root.gap


def test_explain_lists_trust_tier_per_node(conn: sqlcipher3.Connection) -> None:
    link(conn, "facts", ("fact", "1"), [("episode", "7")])
    link(conn, "episodes", ("episode", "7"), [("photo", "h1")])
    info = FakeInfo(
        {
            ("fact", "1"): NodeInfo(confidence=0.9, trust_tier="derived"),
            ("episode", "7"): NodeInfo(confidence=0.8, trust_tier="model"),
        }
    )

    tree = explain(conn, "fact", "1", info=info)

    episode = tree.root.children[0]
    photo = episode.children[0]
    assert (tree.root.confidence, tree.root.trust_tier) == (0.9, "derived")
    assert (episode.confidence, episode.trust_tier) == (0.8, "model")
    assert (photo.confidence, photo.trust_tier) == (None, None)


def test_explain_stops_when_lineage_has_cycle(conn: sqlcipher3.Connection) -> None:
    link(conn, "a", ("fact", "1"), [("fact", "2")])
    link(conn, "b", ("fact", "2"), [("fact", "1")])

    tree = explain(conn, "fact", "1")

    looped = tree.root.children[0].children[0]
    assert (looped.kind, looped.id, looped.children) == ("fact", "1", ())


def test_explain_caps_depth_when_chain_is_long(conn: sqlcipher3.Connection) -> None:
    for n in range(MAX_DEPTH + 5):
        link(conn, "chain", ("fact", str(n)), [("fact", str(n + 1))])

    tree = explain(conn, "fact", "0")

    depth, node = 0, tree.root
    while node.children:
        node = node.children[0]
        depth += 1
    assert depth == MAX_DEPTH
