"""Graph view (task 8.12): people and places joined by shared episodes. Drawn as server-side SVG."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

from pixelpal.api.render import page
from pixelpal.api.state import get_state
from pixelpal.memory.graph import Graph, build_graph

router = APIRouter()


@router.get("/graph")
async def graph_page(request: Request) -> HTMLResponse:
    data: Graph = await get_state(request).run(build_graph)
    positions = {n.key: n for n in data.nodes}
    return page(request, "graph.html", active="/graph", graph=data, positions=positions)


@router.get("/graph.json")
async def graph_json(request: Request) -> JSONResponse:
    data: Graph = await get_state(request).run(build_graph)
    return JSONResponse(
        {
            "nodes": [{"key": n.key, "label": n.label, "kind": n.kind} for n in data.nodes],
            "edges": [
                {"source": e.source, "target": e.target, "weight": e.weight} for e in data.edges
            ],
        }
    )
