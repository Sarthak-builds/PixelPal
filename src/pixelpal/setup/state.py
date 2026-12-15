"""Setup state: which step the wizard is on, and what the machine looks like (spec 12).

The step is stored in `config.toml` under `[setup]`, so a person who quits can come back. The key
trap (grill Q12): `pp init` replaces a key silently when the database is missing. The wizard must
never do that, so `initialise` refuses unless the machine is fresh.
"""

import tomllib
from enum import StrEnum
from pathlib import Path

from pixelpal.config import Settings
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.security.keys import KeyStore
from pixelpal.setup.config_file import SETUP_TABLE


class Step(StrEnum):
    WELCOME = "welcome"
    FOLDERS = "folders"
    LOCATION = "location"
    RECOVERY = "recovery"
    MODELS = "models"
    INDEXING = "indexing"
    DONE = "done"  # the Done page is shown; the person has not pressed Open PixelPal yet
    FINISHED = "finished"  # the person pressed Open PixelPal: the wizard is over


ORDER = tuple(Step)


class Situation(StrEnum):
    FRESH = "fresh"  # no key, no database
    KEY_WITHOUT_DB = "key_without_db"  # an old key exists; a new init would replace it
    DB_WITHOUT_KEY = "db_without_key"  # a database exists but the key is gone
    INITIALISED = "initialised"


class SetupError(RuntimeError):
    """The wizard refused an action because it would destroy data."""


def detect(settings: Settings, store: KeyStore) -> Situation:
    has_key = store.get_key() is not None
    has_db = settings.db_path.exists()
    if has_key and has_db:
        return Situation.INITIALISED
    if has_key:
        return Situation.KEY_WITHOUT_DB
    if has_db:
        return Situation.DB_WITHOUT_KEY
    return Situation.FRESH


def read_step(config_path: Path) -> Step | None:
    """The stored step, or None when the file or the entry is missing or not a known step."""
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    raw = data.get(SETUP_TABLE, {}).get("step")
    try:
        return Step(raw) if isinstance(raw, str) else None
    except ValueError:
        return None


def is_complete(situation: Situation, step: Step | None) -> bool:
    """Done when initialised and the wizard finished or never ran (a CLI-made setup).

    The Done page itself is still wizard: only `FINISHED` ends it (a stored DONE is not enough).
    """
    return situation is Situation.INITIALISED and step in (None, Step.FINISHED)


def next_step(step: Step) -> Step:
    index = ORDER.index(step)
    return ORDER[min(index + 1, len(ORDER) - 1)]


def ensure_database(settings: Settings, store: KeyStore, *, replace_old_key: bool = False) -> None:
    """Create the encrypted database when it does not exist yet. A retry after a crash is a no-op.

    Never replaces a key silently: see `initialise`.
    """
    if detect(settings, store) is Situation.INITIALISED:
        return
    initialise(settings, store, replace_old_key=replace_old_key)


def initialise(settings: Settings, store: KeyStore, *, replace_old_key: bool = False) -> str:
    """Create the encrypted database. Returns the recovery code (show it once).

    Refuses when a database exists. Refuses when an old key exists unless the person confirmed
    "start fresh and forget the old key" (`replace_old_key`).
    """
    situation = detect(settings, store)
    if situation is Situation.FRESH:
        return init_database(settings.db_path, SQL_DIR / "schema", store)
    if situation is Situation.KEY_WITHOUT_DB and replace_old_key:
        return init_database(settings.db_path, SQL_DIR / "schema", store)
    raise SetupError(f"setup stopped: {situation.value}")
