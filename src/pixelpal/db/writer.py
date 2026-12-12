"""One writer thread owns the one write connection (ADR 0004)."""

import contextlib
import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path
from types import TracebackType
from typing import Any, Self

import sqlcipher3

from pixelpal.db.connection import open_encrypted

_STOP = object()


class Writer:
    def __init__(self, db_path: Path, key_hex: str) -> None:
        self._queue: queue.Queue[Any] = queue.Queue()
        self._opened: Future[None] = Future()
        self._closed = False
        # Makes "check closed, then enqueue" one step, so no job lands after the stop marker.
        self._gate = threading.Lock()
        self._thread = threading.Thread(
            target=self._run, args=(db_path, key_hex), name="pp-writer", daemon=True
        )
        self._thread.start()
        # Re-raise a wrong-key or bad-path error here, not later inside submit.
        self._opened.result()

    def submit[T](self, fn: Callable[[sqlcipher3.Connection], T]) -> Future[T]:
        future: Future[T] = Future()
        with self._gate:
            if self._closed:
                raise RuntimeError("the writer is closed")
            self._queue.put((fn, future))
        return future

    def close(self) -> None:
        with self._gate:
            if not self._closed:
                self._closed = True
                self._queue.put(_STOP)
        self._thread.join()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _run(self, db_path: Path, key_hex: str) -> None:
        # The connection must be opened here: SQLite connections stay on their thread.
        try:
            conn = open_encrypted(db_path, key_hex)
        except Exception as error:  # noqa: BLE001 - handed to the caller via the future
            self._opened.set_exception(error)
            return
        self._opened.set_result(None)
        try:
            while (item := self._queue.get()) is not _STOP:
                fn, future = item
                self._run_one(conn, fn, future)
        finally:
            conn.close()

    @staticmethod
    def _run_one(
        conn: sqlcipher3.Connection,
        fn: Callable[[sqlcipher3.Connection], Any],
        future: Future[Any],
    ) -> None:
        try:
            result = fn(conn)
            # Commit before the caller sees success: a failed commit must fail the future.
            conn.commit()
        except BaseException as error:  # noqa: BLE001 - every failure goes to the caller
            # Answer the caller first: a failing rollback must never leave the future open.
            future.set_exception(error)
            # The caller already has the first error; a failing rollback adds nothing.
            with contextlib.suppress(Exception):
                conn.rollback()
        else:
            future.set_result(result)
