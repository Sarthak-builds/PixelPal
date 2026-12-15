import io
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import ExifTags, Image

from pixelpal.api.app import create_app
from pixelpal.api.state import AppState
from pixelpal.config import Settings
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.security.keys import KeyStore


class FakeKeyStore:
    """A key store that keeps the key in memory. A fake, not a mock: it really stores."""

    def __init__(self) -> None:
        self.key: str | None = None

    def get_key(self) -> str | None:
        return self.key

    def set_key(self, key_hex: str) -> None:
        self.key = key_hex


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep the developer's real PP_* variables and LOCALAPPDATA out of every test."""
    for name in [n for n in os.environ if n.startswith("PP_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))


@pytest.fixture
def key_store() -> FakeKeyStore:
    return FakeKeyStore()


def make_jpeg(
    taken: str | None = None,
    offset: str | None = None,
    gps_date: str | None = None,
    gps_time: tuple[float, float, float] | None = None,
    gps_lat: tuple[tuple[Any, ...], str] | None = None,
    gps_lon: tuple[tuple[Any, ...], str] | None = None,
    make: str | None = None,
    model: str | None = None,
) -> bytes:
    """A tiny fake JPEG (flat colour) with the EXIF tags given. No real photo is ever used."""
    exif = Image.Exif()
    exif_ifd, gps_ifd = exif.get_ifd(ExifTags.IFD.Exif), exif.get_ifd(ExifTags.IFD.GPSInfo)
    if taken is not None:
        exif_ifd[0x9003] = taken
    if offset is not None:
        exif_ifd[0x9011] = offset
    if gps_date is not None:
        gps_ifd[29] = gps_date
    if gps_time is not None:
        gps_ifd[7] = gps_time
    if gps_lat is not None:
        gps_ifd[1], gps_ifd[2] = gps_lat[1], gps_lat[0]
    if gps_lon is not None:
        gps_ifd[3], gps_ifd[4] = gps_lon[1], gps_lon[0]
    if make is not None:
        exif[0x010F] = make
    if model is not None:
        exif[0x0110] = model
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


@pytest.fixture
def fast_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    """A small scrypt cost, so PIN tests run fast. A module opts in with `usefixtures`."""
    monkeypatch.setenv("PP_PIN_SCRYPT_N", "16")


# --- Web UI fixtures (tests/unit/api) ---
BASE = "http://127.0.0.1:8000"
NOW = datetime(2026, 12, 14, 12, 0, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kw: float) -> None:
        self.now += timedelta(**kw)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def state(tmp_path: Path, key_store: KeyStore, clock: Clock) -> Iterator[AppState]:
    db = tmp_path / "pp.db"
    init_database(db, SQL_DIR / "schema", key_store)
    settings = Settings(db_path=db)
    key = key_store.get_key()
    assert key is not None
    with Writer(db, key) as writer:
        yield AppState(
            settings=settings,
            writer=writer,
            hmac_key=b"test-hmac-key-not-a-secret",
            embedder_factory=FakeEmbedder,
            clock=clock,
        )


@pytest.fixture
def anon(state: AppState) -> TestClient:
    """A client with no session."""
    return TestClient(create_app(state), base_url=BASE)


@pytest.fixture
def client(state: AppState) -> TestClient:
    """A client with a valid session cookie and the CSRF header preset."""
    c = TestClient(create_app(state), base_url=BASE)
    r = c.get(f"/auth?token={state.new_launch_token()}", follow_redirects=False)
    assert r.status_code == 303
    sid = c.cookies["pp_session"]
    c.headers["x-csrf-token"] = state.sessions[sid]
    return c


# --- First-run wizard fixtures (tests/unit/test_wizard_*.py) ---
from dataclasses import dataclass  # noqa: E402

from wizard_fakes import FakeDisk, FakeFiles, FakePicker, FakeSpawner  # noqa: E402

from pixelpal.api.setup_app import create_setup_app  # noqa: E402
from pixelpal.setup.context import SetupContext  # noqa: E402
from pixelpal.setup.worker import WorkerController  # noqa: E402


@dataclass
class Wizard:
    client: TestClient
    ctx: SetupContext
    picker: FakePicker
    disk: FakeDisk
    files: FakeFiles
    spawner: FakeSpawner
    keys: FakeKeyStore
    config_path: Path


@pytest.fixture
def wizard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Wizard:
    """A logged-in client for the setup app, with fakes for the OS parts and a temp config."""
    config_path = tmp_path / "cfg" / "config.toml"
    monkeypatch.setenv("PP_CONFIG_PATH", str(config_path))
    monkeypatch.setenv("PP_PIN_SCRYPT_N", "16")
    picker, disk, files, spawner = FakePicker(), FakeDisk(), FakeFiles(), FakeSpawner()
    keys = FakeKeyStore()
    ctx = SetupContext(
        config_path=config_path,
        key_store=keys,
        hmac_store=FakeKeyStore(),
        picker=picker,
        disk=disk,
        files=files,
        worker=WorkerController(spawner, ["fake-index"]),
        clock=lambda: datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        suggest=lambda: [],
    )
    client = TestClient(create_setup_app(ctx), base_url=BASE)
    token = ctx.registry.new_launch_token()
    assert client.get(f"/auth?token={token}", follow_redirects=False).status_code == 303
    client.headers["x-csrf-token"] = ctx.registry.sessions[client.cookies["pp_session"]]
    return Wizard(client, ctx, picker, disk, files, spawner, keys, config_path)
