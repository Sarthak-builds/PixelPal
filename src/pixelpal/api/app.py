"""FastAPI app factory: Host check, session cookie, CSRF header (ADR 0015)."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from pixelpal.api.guard import install_guard
from pixelpal.api.routes import start
from pixelpal.api.state import AppState

HERE = Path(__file__).resolve().parent


def create_app(state: AppState) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.pp = state
    allowed_host = f"{state.settings.serve_host}:{state.settings.serve_port}"

    install_guard(app, host=allowed_host, registry=state.registry)
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
    app.include_router(start.router)
    return app
