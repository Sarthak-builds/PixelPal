"""Run indexing in a separate process, only while it runs (spec 12, ADR 0024).

Pause is kill, resume is restart. This is safe because the job table keeps the state:
an interrupted job stays `running` in the table until `pixelpal.ingest.jobs.reset_stale`
finds it older than STALE_AFTER (10 min), then puts it back to `pending`. That reset runs
at the start of each stage, so a job interrupted by Pause runs again on a later start.
"""

import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

PAUSE_TIMEOUT_S = 10.0  # time a worker gets to stop after terminate, before kill


class Process(Protocol):
    def poll(self) -> int | None: ...

    def terminate(self) -> None: ...

    def wait(self, timeout: float) -> int:
        """Raise subprocess.TimeoutExpired when the process is still running after `timeout`."""
        ...

    def kill(self) -> None: ...


class Spawner(Protocol):
    def start(self, args: Sequence[str], env: Mapping[str, str]) -> Process: ...


class SubprocessSpawner:
    """Start the worker with subprocess. Output goes to a log file, never to a console."""

    def __init__(self, log_path: Path) -> None:
        self._log_path = log_path

    def start(self, args: Sequence[str], env: Mapping[str, str]) -> Process:
        # The folder may not exist on a first run. Popen keeps its own copy of the handle.
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        with self._log_path.open("ab") as log:
            return subprocess.Popen(
                list(args),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                env=dict(env),
                shell=False,
                creationflags=_creation_flags(),
            )


def _creation_flags() -> int:
    # Windows only: no console window for the worker. Zero elsewhere.
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))


def index_command() -> list[str]:
    """The command that scans, then indexes, with the same Python as the app."""
    return [sys.executable, "-m", "pixelpal.setup.job_main"]


@dataclass(frozen=True)
class WorkerStatus:
    state: Literal["idle", "running", "finished", "failed"]
    exit_code: int | None


class WorkerController:
    """Start, pause and report on one worker process. Holds no state after pause."""

    def __init__(self, spawner: Spawner, command: Sequence[str]) -> None:
        self._spawner = spawner
        self._command = list(command)
        self._process: Process | None = None

    def start(self) -> None:
        if self._is_running():
            return
        self._process = self._spawner.start(self._command, dict(os.environ))

    def resume(self) -> None:
        self.start()

    def pause(self) -> None:
        process = self._process
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=PAUSE_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            process.kill()
        self._process = None

    def status(self) -> WorkerStatus:
        if self._process is None:
            return WorkerStatus(state="idle", exit_code=None)
        code = self._process.poll()
        if code is None:
            return WorkerStatus(state="running", exit_code=None)
        return WorkerStatus(state="finished" if code == 0 else "failed", exit_code=code)

    def _is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None
