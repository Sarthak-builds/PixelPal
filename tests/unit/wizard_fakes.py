"""Fakes for the wizard tests. Real behaviour in memory; no mocks (CLAUDE.md section 8)."""

from collections.abc import Mapping, Sequence
from pathlib import Path


class FakePicker:
    """Returns the next queued folder, or None (cancel) when the queue is empty."""

    def __init__(self) -> None:
        self.queue: list[Path] = []
        self.asked = 0

    def pick(self, initial: Path | None = None) -> Path | None:
        self.asked += 1
        return self.queue.pop(0) if self.queue else None


class FakeDisk:
    def __init__(self, free_gb: float = 100.0, writable: bool = True) -> None:
        self.free_gb = free_gb
        self.writable = writable
        self.existing: set[str] = set()  # paths (as strings) that count as present

    def free_bytes(self, path: Path) -> int:
        return int(self.free_gb * 1024**3)

    def can_write(self, folder: Path) -> bool:
        return self.writable

    def exists(self, path: Path) -> bool:
        return str(path) in self.existing

    def drive_kind(self, path: Path) -> str:
        return "fixed"


class FakeFiles:
    """`present` maps a file name to its bytes; a missing name means the file is absent."""

    def __init__(self, everything_present: bool = True) -> None:
        self.everything_present = everything_present

    def size(self, path: Path) -> int | None:
        return 1024 * 1024 if self.everything_present else None

    def sha256(self, path: Path) -> str:
        return "0" * 64


class FakeProcess:
    def __init__(self) -> None:
        self.code: int | None = None

    def poll(self) -> int | None:
        return self.code

    def terminate(self) -> None:
        self.code = -15

    def wait(self, timeout: float) -> int:
        return self.code if self.code is not None else 0

    def kill(self) -> None:
        self.code = -9


class FakeSpawner:
    def __init__(self) -> None:
        self.started: list[FakeProcess] = []

    def start(self, args: Sequence[str], env: Mapping[str, str]) -> FakeProcess:
        process = FakeProcess()
        self.started.append(process)
        return process
