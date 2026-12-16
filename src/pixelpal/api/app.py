"""FastAPI app factory: Host check, session cookie, CSRF header (ADR 0015)."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from pixelpal.api.guard import install_guard
from pixelpal.api.routes import (
    data,
    folders,
    forget,
    graph,
    guide,
    jobs,
    people,
    people_detail,
    people_faces,
    photos,
    photos_page,
    review,
    search,
    why,
)
from pixelpal.api.state import AppState

HERE = Path(__file__).resolve().parent


def create_app(state: AppState) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.pp = state
    allowed_host = f"{state.settings.serve_host}:{state.settings.serve_port}"

    install_guard(app, host=allowed_host, registry=state.registry)
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
    for module in (
        photos,
        photos_page,
        search,
        people,
        people_faces,
        people_detail,
        review,
        why,
        jobs,
        forget,
    ):
        app.include_router(module.router)
    for module in (graph, guide, data, folders):
        app.include_router(module.router)
    return app
