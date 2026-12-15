"""Open the one writer and bring the schema up to date (ADR 0004).

A database made by an older version keeps working: every unapplied migration runs when the app
opens it. Migrations are idempotent per version, so opening twice does nothing.
"""

from pathlib import Path

from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer


def open_migrated_writer(db_path: Path, key_hex: str, schema_dir: Path | None = None) -> Writer:
    writer = Writer(db_path, key_hex)
    folder = schema_dir if schema_dir is not None else SQL_DIR / "schema"
    try:
        writer.submit(lambda conn: migrate(conn, folder)).result()
    except Exception:
        writer.close()
        raise
    return writer
