"""Forward-only migrations: sql/schema/NNNN_name.sql, applied in version order (ADR 0004)."""

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.times import utc_text

_NAME = re.compile(r"^(\d{4})_(.+)\.sql$")


class MigrationChecksumError(Exception):
    """An applied migration file was edited. Add a new migration instead."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str
    checksum: str


def load_migrations(schema_dir: Path) -> list[Migration]:
    migrations = []
    for path in schema_dir.glob("*.sql"):
        match = _NAME.match(path.name)
        if match is None:
            raise ValueError(f"migration file name must be NNNN_name.sql: {path.name}")
        raw = path.read_bytes()
        migrations.append(
            Migration(int(match[1]), match[2], raw.decode("utf-8"), hashlib.sha256(raw).hexdigest())
        )
    versions = [m.version for m in migrations]
    if len(versions) != len(set(versions)):
        raise ValueError("duplicate migration version numbers in the schema folder")
    return sorted(migrations, key=lambda m: m.version)


def migrate(conn: sqlcipher3.Connection, schema_dir: Path) -> list[int]:
    """Apply every migration not yet applied. Returns the versions applied now."""
    conn.executescript(load_sql("internal/create_schema_migrations.sql"))
    already = dict(conn.execute(load_sql("internal/select_applied_migrations.sql")).fetchall())
    applied: list[int] = []
    for migration in load_migrations(schema_dir):
        if migration.version in already:
            if already[migration.version] != migration.checksum:
                name = f"{migration.version:04d}_{migration.name}"
                raise MigrationChecksumError(f"migration {name} changed after it was applied")
            continue
        # One transaction per file: a failing file leaves nothing half done.
        try:
            conn.executescript(f"begin;\n{migration.sql}\n")
            conn.execute(
                load_sql("internal/insert_applied_migration.sql"),
                (
                    migration.version,
                    migration.name,
                    utc_text(datetime.now(UTC)),
                    migration.checksum,
                ),
            )
            conn.commit()
        except sqlcipher3.Error:
            conn.rollback()
            raise
        applied.append(migration.version)
    return applied
