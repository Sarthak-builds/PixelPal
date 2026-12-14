"""The first-run wizard app (spec 12). Same guard as the main app; pages in `routes/setup_*.py`."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from pixelpal.api.guard import install_guard
from pixelpal.api.routes import (
    setup_diagnostics,
    setup_done,
    setup_folders,
    setup_indexing,
    setup_location,
    setup_models,
    setup_pin,
    setup_recovery,
    setup_welcome,
)
from pixelpal.api.setup_common import page_url
from pixelpal.setup.context import SetupContext

HERE = Path(__file__).resolve().parent
PAGES = (
    setup_welcome,
    setup_folders,
    setup_location,
    setup_pin,
    setup_recovery,
    setup_models,
    setup_indexing,
    setup_done,
    setup_diagnostics,
)


def create_setup_app(ctx: SetupContext) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.setup = ctx
    settings = ctx.settings()
    install_guard(app, host=f"{settings.serve_host}:{settings.serve_port}", registry=ctx.registry)
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    @app.get("/")
    @app.get("/setup")
    async def start() -> RedirectResponse:
        return RedirectResponse(page_url(ctx.current_step()), status_code=303)

    for module in PAGES:
        app.include_router(module.router)
    return app
