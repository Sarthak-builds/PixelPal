"""why page: the provenance tree of one fact, episode or answer (ADR 0013). Ids only."""

import re
from dataclasses import dataclass

import sqlcipher3
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import page
from pixelpal.api.state import get_state
from pixelpal.db.sql import load_sql
from pixelpal.memory.provenance import InfoLookup, NodeInfo, ProvenanceNode, explain

router = APIRouter()
KINDS = frozenset({"answer", "episode", "fact"})
SHORT_ID = 12
_HASH = re.compile(r"[0-9a-f]{64}")
_NUMBER = re.compile(r"[0-9]{1,18}")


@dataclass(frozen=True)
class NodeView:
    """What the template shows. A photo node keeps its full hash only for the thumbnail URL."""

    kind: str
    shown: str
    photo: str | None
    process: str | None
    version: str | None
    confidence: float | None
    trust_tier: str | None
    gap: bool
    children: tuple["NodeView", ...]


def _view(node: ProvenanceNode) -> NodeView:
    is_hash = _HASH.fullmatch(node.id) is not None
    return NodeView(
        kind=node.kind,
        shown=node.id[:SHORT_ID] if is_hash else node.id,
        photo=node.id if node.kind == "photo" and is_hash else None,
        process=node.process,
        version=node.version,
        confidence=node.confidence,
        trust_tier=node.trust_tier,
        gap=node.gap,
        children=tuple(_view(child) for child in node.children),
    )


def _fact_info(conn: sqlcipher3.Connection, kind: str, id_: str) -> NodeInfo | None:
    if kind != "fact" or _NUMBER.fullmatch(id_) is None:
        return None
    row = conn.execute(load_sql("internal/select_fact_info.sql"), (int(id_),)).fetchone()
    return None if row is None else NodeInfo(confidence=float(row[0]), trust_tier=str(row[1]))


def _lookup(conn: sqlcipher3.Connection) -> InfoLookup:
    return lambda kind, id_: _fact_info(conn, kind, id_)


@router.get("/why/{kind}/{node_id}")
async def why(kind: str, node_id: str, request: Request) -> HTMLResponse:
    if kind not in KINDS:
        raise HTTPException(status_code=404)
    state = get_state(request)

    def work(conn: sqlcipher3.Connection) -> ProvenanceNode:
        return explain(conn, kind, node_id, info=_lookup(conn)).root

    root = await state.run(work)
    return page(request, "why.html", kind=kind, root=_view(root))
