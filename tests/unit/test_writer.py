import threading
import time
from pathlib import Path

import pytest

from pixelpal.db.connection import open_encrypted
from pixelpal.db.writer import Writer

KEY = "ab" * 32
INSERT = "insert into notes (body) values (?)"


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "writer.db"
    conn = open_encrypted(path, KEY)
    conn.execute("create table notes (id integer primary key, body text)")
    conn.commit()
    conn.close()
    return path


def test_writer_serialises_writes_when_called_from_threads(db_path: Path) -> None:
    lock = threading.Lock()
    state = {"active": 0, "max_active": 0}

    def write(conn, n):  # type: ignore[no-untyped-def]
        with lock:
            state["active"] += 1
            state["max_active"] = max(state["max_active"], state["active"])
        time.sleep(0.001)  # long enough that overlapping calls would be seen
        conn.execute("insert into notes (body) values (?)", (str(n),))
        with lock:
            state["active"] -= 1

    with Writer(db_path, KEY) as writer:
        futures = []

        def producer(base: int) -> None:
            for i in range(10):
                futures.append(writer.submit(lambda c, n=base + i: write(c, n)))

        threads = [threading.Thread(target=producer, args=(t * 100,)) for t in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        for f in futures:
            f.result(timeout=10)

    reader = open_encrypted(db_path, KEY)
    count = reader.execute("select count(*) from notes").fetchone()[0]
    reader.close()
    assert state["max_active"] == 1
    assert count == 80


def test_no_database_locked_error_when_four_readers_and_one_writer(db_path: Path) -> None:
    stop = threading.Event()
    errors: list[BaseException] = []
    reads = [0]

    def reader() -> None:
        conn = open_encrypted(db_path, KEY)
        try:
            while not stop.is_set():
                conn.execute("select count(*) from notes").fetchone()
                reads[0] += 1
        except Exception as error:  # noqa: BLE001 - the test reports every failure kind
            errors.append(error)
        finally:
            conn.close()

    threads = [threading.Thread(target=reader) for _ in range(4)]
    with Writer(db_path, KEY) as writer:
        for t in threads:
            t.start()
        futures = [
            writer.submit(
                lambda c, n=n: c.execute("insert into notes (body) values (?)", (str(n),))
            )
            for n in range(50)
        ]
        for f in futures:
            f.result(timeout=30)
        stop.set()
        for t in threads:
            t.join()

    assert errors == []
    assert reads[0] > 0


def test_error_reaches_future_and_next_write_works_when_fn_raises(db_path: Path) -> None:
    def failing(conn):  # type: ignore[no-untyped-def]
        conn.execute("insert into notes (body) values ('half done')")
        raise ValueError("boom")

    with Writer(db_path, KEY) as writer:
        bad = writer.submit(failing)
        good = writer.submit(lambda c: c.execute("select count(*) from notes").fetchone()[0])
        with pytest.raises(ValueError, match="boom"):
            bad.result(timeout=5)
        # The half-done insert was rolled back, so the next write sees no rows.
        assert good.result(timeout=5) == 0


def test_close_finishes_queued_writes_when_called_right_after_submit(db_path: Path) -> None:
    writer = Writer(db_path, KEY)
    futures = [
        writer.submit(lambda c, n=n: c.execute("insert into notes (body) values (?)", (str(n),)))
        for n in range(20)
    ]
    writer.close()
    assert all(f.done() and f.exception() is None for f in futures)


def test_submit_raises_when_writer_is_closed(db_path: Path) -> None:
    writer = Writer(db_path, KEY)
    writer.close()
    with pytest.raises(RuntimeError, match="closed"):
        writer.submit(lambda c: None)
