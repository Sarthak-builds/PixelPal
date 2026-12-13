"""documents page routes: masked lists and details only. The reveal route is not here (ADR 0021)."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from pixelpal.api.render import page
from pixelpal.api.state import get_state
from pixelpal.memory.documents import get_document, list_documents

router = APIRouter()


@router.get("/documents", response_class=HTMLResponse)
async def documents_list(request: Request) -> HTMLResponse:
    state = get_state(request)
    documents = await state.run(list_documents)
    return page(request, "documents.html", active="/documents", documents=documents)


@router.get("/documents/{doc_id}", response_class=HTMLResponse)
async def document_detail(doc_id: int, request: Request) -> HTMLResponse:
    state = get_state(request)
    detail = await state.run(lambda conn: get_document(conn, doc_id))
    if detail is None:
        raise HTTPException(status_code=404)
    return page(request, "document.html", active="/documents", doc=detail)
