"""Create the encrypted database for the first time (`pp init`)."""

from pathlib import Path

from pixelpal.db.connection import open_encrypted
from pixelpal.db.migrate import migrate
from pixelpal.security.keys import KeyStore, generate_key, recovery_code


class AlreadyInitialisedError(Exception):
    """The database file already exists. Init never replaces it or its key."""


def init_database(db_path: Path, schema_dir: Path, store: KeyStore) -> str:
    """Make the key, create the database, apply migrations. Returns the recovery code.

    The key goes into the key store last. If anything fails, the partial database files are
    removed, so a retry is possible and no orphan key is left behind.
    """
    if db_path.exists():
        raise AlreadyInitialisedError("the database already exists; its key is not replaced")
    key = generate_key()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        conn = open_encrypted(db_path, key)
        try:
            migrate(conn, schema_dir)
        finally:
            conn.close()
        store.set_key(key)
        created = True
    finally:
        if not created:
            # Only the files SQLite itself makes: never anything else in the folder.
            for suffix in ("", "-wal", "-shm", "-journal"):
                Path(f"{db_path}{suffix}").unlink(missing_ok=True)
    return recovery_code(key)
