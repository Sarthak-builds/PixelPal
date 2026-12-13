"""Graph view data: people, places, and the episodes they share (ADR 0012). A view over tables."""

import math
from dataclasses import dataclass

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.people import list_people
from pixelpal.memory.place_views import list_places

EDGE_LIMIT = 200


@dataclass(frozen=True)
class Node:
    key: str  # "person:3" or "place:7"
    label: str
    kind: str
    x: float
    y: float


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    weight: int


@dataclass(frozen=True)
class Graph:
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]


def build_graph(conn: sqlcipher3.Connection, *, size: float = 600.0) -> Graph:
    """People on an inner ring, places on an outer ring. Only nodes that have an edge appear."""
    rows = conn.execute(load_sql("internal/select_graph_edges.sql"), (EDGE_LIMIT,)).fetchall()
    edges = tuple(Edge(f"person:{p}", f"place:{pl}", int(n)) for p, pl, n in rows)
    people = {
        f"person:{p.id}": p.display_name or f"Person {p.id}"
        for p in list_people(conn, include_hidden=False)
    }
    places = {f"place:{p.id}": p.name for p in list_places(conn)}
    used_people = sorted({e.source for e in edges})
    used_places = sorted({e.target for e in edges})
    centre = size / 2
    nodes = [
        *_ring(used_people, people, "person", centre, size * 0.18),
        *_ring(used_places, places, "place", centre, size * 0.40),
    ]
    return Graph(tuple(nodes), edges)


def _ring(
    keys: list[str], labels: dict[str, str], kind: str, centre: float, radius: float
) -> list[Node]:
    count = max(len(keys), 1)
    return [
        Node(
            key,
            labels.get(key, key),
            kind,
            round(centre + radius * math.cos(2 * math.pi * i / count), 1),
            round(centre + radius * math.sin(2 * math.pi * i / count), 1),
        )
        for i, key in enumerate(keys)
    ]
