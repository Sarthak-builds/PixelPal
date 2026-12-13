"""Provenance tree (ADR 0013; architecture.md section 7.6).

`explain` walks `lineage` from one output row down to photo content hashes. A node with no lineage
that is not a photo is a gap: it is marked, never raised.
"""

import json
from dataclasses import dataclass
from typing import Protocol

import sqlcipher3

from pixelpal.db.sql import load_sql

MAX_DEPTH = 10
PHOTO_KIND = "photo"


@dataclass(frozen=True)
class NodeInfo:
    confidence: float | None = None
    trust_tier: str | None = None


@dataclass(frozen=True)
class ProvenanceNode:
    kind: str
    id: str
    process: str | None
    version: str | None
    confidence: float | None = None
    trust_tier: str | None = None
    gap: bool = False
    children: tuple["ProvenanceNode", ...] = ()


@dataclass(frozen=True)
class ProvenanceTree:
    root: ProvenanceNode


class InfoLookup(Protocol):
    def __call__(self, kind: str, id_: str) -> NodeInfo | None: ...


def no_info(kind: str, id_: str) -> NodeInfo | None:
    return None


def _walk(
    conn: sqlcipher3.Connection,
    kind: str,
    id_: str,
    info: InfoLookup,
    path: frozenset[tuple[str, str]],
) -> ProvenanceNode:
    rows = conn.execute(load_sql("internal/select_lineage_inputs.sql"), (kind, id_)).fetchall()
    process, version = (rows[0][2], rows[0][3]) if rows else (None, None)
    found = info(kind, id_) or NodeInfo()
    # A cycle or the depth cap stops the walk here; the node keeps no children.
    stop = (kind, id_) in path or len(path) >= MAX_DEPTH
    below = path | {(kind, id_)}
    children = () if stop else tuple(_walk(conn, r[0], r[1], info, below) for r in rows)
    gap = not rows and kind != PHOTO_KIND
    return ProvenanceNode(
        kind, id_, process, version, found.confidence, found.trust_tier, gap, children
    )


def _answer_tree(conn: sqlcipher3.Connection, id_: str, info: InfoLookup) -> ProvenanceNode:
    """An answer holds episode, fact and photo ids. Facts keep their own lineage below them."""
    row = conn.execute(load_sql("internal/select_answer.sql"), (id_,)).fetchone()
    if row is None:
        return ProvenanceNode("answer", id_, None, None, gap=True)
    episodes, facts, photos = (json.loads(v) for v in row)
    leaf = [ProvenanceNode("episode", str(e), None, None) for e in episodes]
    walked = [_walk(conn, "fact", str(f), info, frozenset({("answer", id_)})) for f in facts]
    shown = [ProvenanceNode(PHOTO_KIND, str(p), None, None) for p in photos]
    return ProvenanceNode("answer", id_, None, None, children=(*leaf, *walked, *shown))


def explain(
    conn: sqlcipher3.Connection, kind: str, id_: str, *, info: InfoLookup = no_info
) -> ProvenanceTree:
    if kind == "answer":
        return ProvenanceTree(_answer_tree(conn, id_, info))
    return ProvenanceTree(_walk(conn, kind, id_, info, frozenset()))


def render_tree(tree: ProvenanceTree, *, id_width: int | None = None) -> list[str]:
    """One line per node, two spaces of indent per level. Ids and numbers only."""
    lines: list[str] = []

    def add(node: ProvenanceNode, depth: int) -> None:
        shown = node.id if id_width is None or node.kind != PHOTO_KIND else node.id[:id_width]
        parts = [f"{'  ' * depth}{node.kind} {shown}"]
        if node.process is not None:
            parts.append(f"process={node.process}  version={node.version}")
        if node.confidence is not None:
            parts.append(f"confidence={node.confidence:.2f}")
        if node.trust_tier is not None:
            parts.append(f"tier={node.trust_tier}")
        if node.gap:
            parts.append("GAP")
        lines.append("  ".join(parts))
        for child in node.children:
            add(child, depth + 1)

    add(tree.root, 0)
    return lines


def uncovered_facts(conn: sqlcipher3.Connection) -> list[int]:
    """Ids of derived facts with no lineage path to a photo. The target is an empty list."""
    return [int(r[0]) for r in conn.execute(load_sql("internal/select_uncovered_facts.sql"))]


def count_derived_facts(conn: sqlcipher3.Connection) -> int:
    return int(conn.execute(load_sql("internal/count_derived_facts.sql")).fetchone()[0])
