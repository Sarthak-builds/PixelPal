import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from conftest import FakeKeyStore

from pixelpal.db.connection import open_encrypted
from pixelpal.db.init import init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.ingest.hashing import sha256_file
from pixelpal.ingest.scanner import scan_folders

NOW = datetime(2026, 12, 13, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def db(tmp_path: Path) -> tuple[Path, str]:
    db_path = tmp_path / "data" / "pixelpal.db"
    store = FakeKeyStore()
    init_database(db_path, SQL_DIR / "schema", store)
    assert store.key is not None
    return db_path, store.key


@pytest.fixture
def writer(db: tuple[Path, str]) -> Iterator[Writer]:
    with Writer(*db) as active:
        yield active


def make_photo(folder: Path, name: str, content: bytes, age_seconds: int = 3600) -> Path:
    """A fake photo: any bytes with an image suffix. Its mtime is `age_seconds` before NOW."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(content)
    stamp = NOW.timestamp() - age_seconds
    os.utime(path, (stamp, stamp))
    return path


def count_rows(db: tuple[Path, str], table: str) -> int:
    conn = open_encrypted(*db)
    try:
        return int(conn.execute(f"select count(*) from {table}").fetchone()[0])  # noqa: S608
    finally:
        conn.close()


def query(db: tuple[Path, str], sql: str) -> list[tuple[object, ...]]:
    conn = open_encrypted(*db)
    try:
        return [tuple(row) for row in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_scan_creates_jobs_once_when_run_twice(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    make_photo(source, "a.jpg", b"photo a")
    make_photo(source, "b.jpg", b"photo b")

    first = scan_folders([source], writer, NOW)
    second = scan_folders([source], writer, NOW)

    assert first.jobs_created == 14  # seven stages per photo
    assert second.jobs_created == 0
    assert (count_rows(db, "photos"), count_rows(db, "files"), count_rows(db, "jobs")) == (2, 2, 14)


def test_path_updates_and_no_job_is_added_when_file_is_renamed(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    old = make_photo(source, "a.jpg", b"photo a")
    scan_folders([source], writer, NOW)
    new = old.rename(source / "renamed.jpg")

    report = scan_folders([source], writer, NOW)

    assert report.moved == 1
    assert report.jobs_created == 0  # same photo: no new job
    assert query(db, "select path, status from files") == [(str(new), "present")]
    assert (count_rows(db, "photos"), count_rows(db, "jobs")) == (1, 7)


def test_missing_file_marked_missing_when_removed(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    make_photo(source, "a.jpg", b"photo a")
    gone = make_photo(source, "b.jpg", b"photo b")
    scan_folders([source], writer, NOW)
    gone.unlink()

    report = scan_folders([source], writer, NOW)

    assert report.missing == 1
    assert query(db, "select status, count(*) from files group by status order by status") == [
        ("missing", 1),
        ("present", 1),
    ]
    assert (count_rows(db, "photos"), count_rows(db, "jobs")) == (2, 14)  # nothing is deleted


def test_other_folders_left_alone_when_a_copy_appears_elsewhere(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    folder_b = tmp_path / "b"
    folder_a = tmp_path / "a"
    original = make_photo(folder_b, "x.jpg", b"same bytes")
    scan_folders([folder_b], writer, NOW)
    make_photo(folder_a, "x.jpg", b"same bytes")  # a copy of the photo in another folder

    report = scan_folders([folder_a], writer, NOW)  # folder b is not scanned this time

    assert report.moved == 0
    assert query(db, "select path from files order by path") == [
        (str(folder_a / "x.jpg"),),
        (str(original),),
    ]


def test_files_stay_present_when_a_source_folder_is_not_found(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    make_photo(source, "a.jpg", b"photo a")
    scan_folders([source], writer, NOW)

    report = scan_folders([tmp_path / "unplugged_drive"], writer, NOW)

    assert report.folders_not_found == 1
    assert query(db, "select status from files") == [("present",)]


def test_file_is_skipped_until_stable_when_mtime_is_recent(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    make_photo(source, "copying.jpg", b"half copied", age_seconds=2)
    make_photo(source, "done.jpg", b"finished", age_seconds=20)

    first = scan_folders([source], writer, NOW)
    later = scan_folders([source], writer, NOW + timedelta(seconds=10))

    assert (first.waiting, first.jobs_created) == (1, 7)  # only the old file is taken
    assert (later.waiting, later.jobs_created) == (0, 7)  # 10 s later the file is stable
    assert count_rows(db, "photos") == 2  # and it joined as the second photo


def test_known_file_stays_present_when_it_is_written_again(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    path = make_photo(source, "a.jpg", b"first version")
    scan_folders([source], writer, NOW)
    make_photo(source, "a.jpg", b"first version, now longer", age_seconds=1)  # written again

    report = scan_folders([source], writer, NOW)

    assert (report.waiting, report.missing) == (1, 0)
    assert query(db, "select path, status from files") == [(str(path), "present")]


def snapshot(folder: Path) -> list[tuple[str, int, int, bytes]]:
    """Every name, size, mtime and content under the folder, as plain values."""
    return [
        (str(p.relative_to(folder)), p.stat().st_size, p.stat().st_mtime_ns, p.read_bytes())
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    ]


def test_source_folder_is_unchanged_when_scan_runs(tmp_path: Path, writer: Writer) -> None:
    source = tmp_path / "photos"
    make_photo(source, "a.jpg", b"photo a")
    make_photo(source / "sub", "b.png", b"photo b")
    make_photo(source, "notes.txt", b"not a photo")
    before = snapshot(source)

    scan_folders([source], writer, NOW)
    scan_folders([source], writer, NOW)

    assert snapshot(source) == before  # same names, sizes, times and bytes: nothing was written


def hasher_failing_on(bad_name: str) -> Callable[[Path], str]:
    """A fake hasher: it fails for one file name, like a locked file, and works for the rest."""

    def hash_file(path: Path) -> str:
        if path.name == bad_name:
            raise PermissionError(f"locked: {path}")
        return sha256_file(path)

    return hash_file


def test_scan_skips_file_and_counts_it_when_file_cannot_be_read(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    make_photo(source, "locked.jpg", b"held by another program")
    make_photo(source, "fine.jpg", b"readable")

    report = scan_folders([source], writer, NOW, hash_file=hasher_failing_on("locked.jpg"))

    assert report.unreadable == 1
    assert (report.new_photos, report.jobs_created) == (1, 7)  # the readable file was still taken


def test_known_file_stays_present_when_it_cannot_be_read_now(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    make_photo(source, "a.jpg", b"photo a")
    scan_folders([source], writer, NOW)
    make_photo(source, "a.jpg", b"photo a, changed")  # changed, and now locked

    report = scan_folders([source], writer, NOW, hash_file=hasher_failing_on("a.jpg"))

    assert (report.unreadable, report.missing) == (1, 0)  # it is on disk, so it is not missing
    assert query(db, "select status from files") == [("present",)]


def test_edit_counted_and_old_photo_kept_when_file_content_changes(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    source = tmp_path / "photos"
    make_photo(source, "a.jpg", b"original")
    scan_folders([source], writer, NOW)
    make_photo(source, "a.jpg", b"edited in an editor")  # same path, new bytes, stable

    report = scan_folders([source], writer, NOW)

    assert (report.edited, report.new_photos, report.jobs_created) == (1, 1, 7)
    # ADR 0010: an edited file is a new photo; the old photo stays until the owner forgets it.
    assert (count_rows(db, "photos"), count_rows(db, "files"), count_rows(db, "jobs")) == (2, 1, 14)


def test_scan_skips_photo_when_tombstone_exists(
    tmp_path: Path, db: tuple[Path, str], writer: Writer
) -> None:
    from pixelpal.memory.forget import forget_photo_conn  # a hard forget leaves the file on disk

    key = b"k" * 32
    folder = tmp_path / "pics"
    make_photo(folder, "a.jpg", b"one")
    scan_folders([folder], writer, NOW, hmac_key=lambda: key)
    photo = str(query(db, "select content_hash from photos")[0][0])
    writer.submit(lambda conn: forget_photo_conn(conn, photo, now=NOW, hmac_key=key)).result()

    report = scan_folders([folder], writer, NOW, hmac_key=lambda: key)

    assert (report.new_photos, report.forgotten, report.jobs_created) == (0, 1, 0)
    assert count_rows(db, "photos") == 0
    assert count_rows(db, "files") == 0
