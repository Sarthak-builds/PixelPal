"""One server, two apps: the wizard until setup is done, then the normal app (spec 12).

They share one session registry, so the person stays signed in when the app switches.
"""

from collections.abc import Callable, MutableMapping
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI

from pixelpal.api.app import create_app
from pixelpal.api.setup_app import create_setup_app
from pixelpal.api.state import AppState
from pixelpal.db.session import open_migrated_writer
from pixelpal.db.writer import Writer
from pixelpal.perception.embedder import Embedder
from pixelpal.security.keys import KeyStore, get_or_create_hmac_key
from pixelpal.setup.config_file import default_config_path
from pixelpal.setup.context import SetupContext
from pixelpal.setup.folder_picker import SubprocessFolderPicker
from pixelpal.setup.location import OsDiskProbe
from pixelpal.setup.models import OsFileProbe
from pixelpal.setup.worker import SubprocessSpawner, WorkerController, index_command

Scope = MutableMapping[str, Any]
Receive = Callable[..., Any]
Send = Callable[..., Any]


class Gateway:
    """An ASGI app. While setup is not complete every request goes to the wizard."""

    def __init__(self, ctx: SetupContext, build_main: Callable[[SetupContext], FastAPI]) -> None:
        self.ctx = ctx
        self._build_main = build_main
        self._setup = create_setup_app(ctx)
        self._main: FastAPI | None = None
        self._writer: Writer | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._select()(scope, receive, send)

    def _select(self) -> FastAPI:
        if self._main is None and self.ctx.complete():
            self._main = self._build_main(self.ctx)
            self._writer = self._main.state.pp.writer
        return self._main or self._setup

    def close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            self._writer = None


def make_main_builder(
    hmac_store: Callable[[], KeyStore], embedder_factory: Callable[[], Embedder]
) -> Callable[[SetupContext], FastAPI]:
    """The builder the gateway calls once, when setup is complete."""

    def build(ctx: SetupContext) -> FastAPI:
        settings = ctx.settings()
        key = ctx.key_store.get_key()
        if key is None:
            raise RuntimeError("setup is complete but the key is missing")
        state = AppState(
            settings=settings,
            writer=open_migrated_writer(settings.db_path, key),
            hmac_key=get_or_create_hmac_key(hmac_store()),
            embedder_factory=embedder_factory,
            clock=ctx.clock,
            registry=ctx.registry,
        )
        app = create_app(state)
        app.state.setup = ctx  # the folders page needs the picker, the config file and the worker
        return app

    return build


def build_gateway(
    key_store: KeyStore,
    hmac_store: Callable[[], KeyStore],
    embedder_factory: Callable[[], Embedder],
) -> Gateway:
    """The real gateway: OS parts, the config file in the app data folder, the real worker."""
    config_path = default_config_path()
    ctx = SetupContext(
        config_path=config_path,
        key_store=key_store,
        hmac_store=hmac_store(),
        picker=SubprocessFolderPicker(),
        disk=OsDiskProbe(),
        files=OsFileProbe(),
        worker=WorkerController(
            SubprocessSpawner(config_path.parent / "logs" / "worker.log"), index_command()
        ),
        clock=lambda: datetime.now(UTC),
    )
    return Gateway(ctx, make_main_builder(lambda: ctx.hmac_store, embedder_factory))
