from datetime import UTC, datetime
from pathlib import Path

from pixelpal.db.backup import backup_database
from pixelpal.db.connection import open_encrypted
from pixelpal.security.keys import generate_key


def _make_db(tmp_path: Path) -> tuple[Path, str]:
    db = tmp_path / "pixelpal.db"
    key = generate_key()
    conn = open_encrypted(db, key)
    conn.execute("create table note (body text)")
    conn.execute("insert into note values ('before backup')")
    conn.commit()
    conn.close()
    return db, key


def test_backup_keeps_three_snapshots_when_run_four_times(tmp_path: Path) -> None:
    db, key = _make_db(tmp_path)

    for _ in range(4):
        backup_database(db, key)

    assert len(list((tmp_path / "backups").glob("pixelpal-*.db"))) == 3


def test_backup_opens_with_key_when_restored(tmp_path: Path) -> None:
    db, key = _make_db(tmp_path)

    snapshot = backup_database(db, key)

    restored = open_encrypted(snapshot, key)
    try:
        rows = restored.execute("select body from note").fetchall()
    finally:
        restored.close()
    assert rows == [("before backup",)]
    assert b"before backup" not in snapshot.read_bytes()  # still encrypted


def test_backup_keeps_neighbour_files_when_pruning(tmp_path: Path) -> None:
    db, key = _make_db(tmp_path)
    folder = tmp_path / "backups"
    folder.mkdir()
    neighbour = folder / "notes.txt"
    neighbour.write_text("mine")
    lookalike = folder / "pixelpal-old.db"
    lookalike.write_text("mine too")

    for _ in range(5):
        backup_database(db, key)

    assert neighbour.read_text() == "mine"
    assert lookalike.read_text() == "mine too"


def test_backup_names_stay_unique_when_clock_does_not_move(tmp_path: Path) -> None:
    db, key = _make_db(tmp_path)
    frozen = datetime(2026, 12, 13, 10, 15, 0, tzinfo=UTC)

    first = backup_database(db, key, now=lambda: frozen)
    second = backup_database(db, key, now=lambda: frozen)

    assert first != second
    assert first.exists()
    assert second.exists()
    assert second.name > first.name  # name order is time order, so pruning removes the oldest
