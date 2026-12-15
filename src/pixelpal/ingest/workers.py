"""The worker loop: run one stage over all pending jobs, in batches (ADR 0010).

A stage has two halves. `compute` runs in a worker thread and touches no database. `save` runs in
the Writer, in the same transaction that marks the job `done`. If the program dies between the
two, nothing was saved and the job is still `running`: it is reset and run again later.
"""

import asyncio
import logging
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Protocol

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.db.writer import Writer
from pixelpal.ingest.jobs import Job, claim, fail, finish, release, reset_stale

log = logging.getLogger("pixelpal.worker")


@dataclass(frozen=True)
class SourceFile:
    path: Path
    data: bytes
    mtime_utc: datetime


class Stage[R](Protocol):
    @property
    def name(self) -> str: ...

    @property
    def model_id(self) -> str: ...

    def compute(self, source: SourceFile) -> R: ...

    def save(self, conn: sqlcipher3.Connection, content_hash: str, result: R) -> None: ...


@dataclass
class StageReport:
    done: int = 0
    retry_later: int = 0  # failed this run, attempts left: the next run tries again
    gave_up: int = 0  # failed for the last time
    no_file: int = 0  # no present file to read: the job waits, unchanged


async def run_stage[R](
    writer: Writer, stage: Stage[R], now: Callable[[], datetime], batch_size: int = 32
) -> StageReport:
    report = StageReport()
    await _submit(writer, lambda conn: reset_stale(conn, now()))
    after = ""
    while True:
        take = partial(_claim_batch, stage=stage, limit=batch_size, now=now(), after=after)
        batch = await _submit(writer, take)
        if not batch:
            break
        after = batch[-1][0].content_hash
        for job, path in batch:
            await _process(writer, stage, job, path, now, report)
    return report


def _claim_batch[R](
    conn: sqlcipher3.Connection, stage: Stage[R], limit: int, now: datetime, after: str
) -> list[tuple[Job, Path | str | None]]:
    """Each job comes with its input: a file path, or the stored text for a text stage."""
    jobs = claim(conn, stage.name, stage.model_id, limit, now, after)
    wants_text = bool(getattr(stage, "needs_text", False))
    text_sql = str(getattr(stage, "input_sql", "internal/select_place_input.sql"))
    sql = text_sql if wants_text else "internal/select_present_file.sql"
    found: list[tuple[Job, Path | str | None]] = []
    for job in jobs:
        row = conn.execute(load_sql(sql), (job.content_hash,)).fetchone()
        found.append((job, None if row is None else row[0] if wants_text else Path(row[0])))
    return found


async def _process[R](
    writer: Writer,
    stage: Stage[R],
    job: Job,
    path: Path | str | None,
    now: Callable[[], datetime],
    report: StageReport,
) -> None:
    if path is None:
        # No input (no present file, or no stored text yet): the job waits, it did not fail.
        await _submit(writer, lambda conn: release(conn, job, now()))
        report.no_file += 1
        return
    try:
        if isinstance(path, str):  # a text stage: the stored text is the input
            source = SourceFile(Path(), path.encode("utf-8"), now())
        else:
            source = await asyncio.to_thread(_read_source, path)
        result = await asyncio.to_thread(stage.compute, source)
    except Exception as error:  # noqa: BLE001 - a stage may raise anything: record the failed attempt
        # Only the hash, the stage and the error type are logged: never the path (ADR 0010).
        log.warning(
            "job failed",
            extra={
                "content_hash": job.content_hash,
                "stage": stage.name,
                "error": type(error).__name__,
            },
        )
        outcome = await _submit(writer, lambda conn: fail(conn, job, now()))
        if outcome == "failed":
            report.gave_up += 1
        else:
            report.retry_later += 1
        return

    def save(conn: sqlcipher3.Connection) -> None:
        stage.save(conn, job.content_hash, result)
        finish(conn, job, now())

    await _submit(writer, save)
    report.done += 1


def _read_source(path: Path) -> SourceFile:
    stat = path.stat()
    return SourceFile(path, path.read_bytes(), datetime.fromtimestamp(stat.st_mtime, UTC))


def _submit[T](writer: Writer, fn: Callable[[sqlcipher3.Connection], T]) -> "asyncio.Future[T]":
    future: Future[T] = writer.submit(fn)
    return asyncio.wrap_future(future)
