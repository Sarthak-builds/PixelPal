import io
import os
import re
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
from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.perception.embedder import FakeEmbedder
from pixelpal.perception.id_docs import verhoeff_valid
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


def make_valid_aadhaar(prefix11: str) -> str:
    """Append the check digit that makes Verhoeff pass. Never write a valid number as a literal."""
    return next(prefix11 + d for d in "0123456789" if verhoeff_valid(prefix11 + d))


@pytest.fixture
def fast_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    """A small scrypt cost, so PIN tests run fast. A module opts in with `usefixtures`."""
    monkeypatch.setenv("PP_PIN_SCRYPT_N", "16")


def to_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return str(value)


def has_valid_window(text: str) -> bool:
    """Does the text hold 12 digits that pass the Verhoeff check (an Aadhaar-like number)?"""
    if re.fullmatch(r"[0-9a-f]{64}", text):
        return False  # a content hash: hex, not a number
    compact = re.sub(r"(?<=\d)[ -](?=\d)", "", text)
    return any(
        verhoeff_valid(run[i : i + 12])
        for run in re.findall(r"\d{12,}", compact)
        for i in range(len(run) - 11)
    )


def valid_number_places(db_path: Path, key: str) -> list[str]:
    """Where a valid 12-digit window (Verhoeff) sits in any table, shadow table or the -wal file.

    Names the place, never the number. The WAL is checkpointed first, so its content is scanned
    in the main file too.

    Integers are skipped in FTS5 shadow tables: their segment ids are 12 to 13 digits long and
    pass the check by chance (found by this test: 3 of 6 hits were such ids). They are not text.
    """
    found: list[str] = []
    conn = open_encrypted(db_path, key)
    try:
        conn.execute("pragma wal_checkpoint(passive)").fetchall()
        tables = [r[0] for r in conn.execute("select name from sqlite_master where type = 'table'")]
        for table in tables:
            for row in conn.execute(f'select * from "{table}"').fetchall():  # noqa: S608
                values = [v for v in row if not (table.startswith("fts_") and isinstance(v, int))]
                found += [table for v in values if has_valid_window(to_text(v))]
    finally:
        conn.close()
    for file in (db_path, db_path.with_name(db_path.name + "-wal")):
        if file.exists() and has_valid_window(file.read_bytes().decode("latin-1")):
            found.append(file.name)
    return found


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
    settings = Settings(db_path=db, pin_scrypt_n=16)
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


PIN = "483920"


@pytest.fixture
def pin_set(state: AppState) -> str:
    """Set the PIN through the real function, with fast scrypt."""
    from pixelpal.security.pin import PinParams, set_pin

    params = PinParams.from_settings(state.settings)
    state.writer.submit(
        lambda conn: set_pin(conn, PIN, state.clock(), params=params, hmac_key=state.hmac_key)
    ).result()
    return PIN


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
