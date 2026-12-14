import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from pixelpal.setup.worker import WorkerController, index_command


class FakeProcess:
    """A process that exits with `exit_code` once it is terminated or killed.

    `exits_on_terminate=False` models a process that ignores terminate, so `wait` times out.
    """

    def __init__(self, exit_code: int | None = None, exits_on_terminate: bool = True) -> None:
        self.exit_code = exit_code
        self.exits_on_terminate = exits_on_terminate
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self.exit_code

    def terminate(self) -> None:
        self.terminated = True
        if self.exits_on_terminate:
            self.exit_code = -15

    def wait(self, timeout: float) -> int:
        if self.exit_code is None:
            raise subprocess.TimeoutExpired(cmd="fake", timeout=timeout)
        return self.exit_code

    def kill(self) -> None:
        self.killed = True
        self.exit_code = -9


class FakeSpawner:
    def __init__(self, processes: Sequence[FakeProcess] = ()) -> None:
        self.queue = list(processes)
        self.calls: list[tuple[list[str], Mapping[str, str]]] = []

    def start(self, args: Sequence[str], env: Mapping[str, str]) -> FakeProcess:
        self.calls.append((list(args), env))
        if self.queue:
            return self.queue.pop(0)
        return FakeProcess()


COMMAND = ["python", "-m", "pixelpal.cli", "index"]


def test_start_runs_the_command_once_when_called_twice() -> None:
    spawner = FakeSpawner()
    controller = WorkerController(spawner, COMMAND)

    controller.start()
    controller.start()

    assert len(spawner.calls) == 1
    assert spawner.calls[0][0] == COMMAND


def test_status_running_while_process_has_no_exit_code() -> None:
    controller = WorkerController(FakeSpawner([FakeProcess(exit_code=None)]), COMMAND)

    controller.start()

    assert controller.status().state == "running"
    assert controller.status().exit_code is None


def test_status_finished_when_exit_zero() -> None:
    controller = WorkerController(FakeSpawner([FakeProcess(exit_code=0)]), COMMAND)

    controller.start()

    assert controller.status().state == "finished"
    assert controller.status().exit_code == 0


def test_status_failed_when_exit_nonzero() -> None:
    controller = WorkerController(FakeSpawner([FakeProcess(exit_code=3)]), COMMAND)

    controller.start()

    assert controller.status().state == "failed"
    assert controller.status().exit_code == 3


def test_pause_terminates_and_status_is_idle() -> None:
    process = FakeProcess(exit_code=None)
    controller = WorkerController(FakeSpawner([process]), COMMAND)
    controller.start()

    controller.pause()

    assert process.terminated is True
    assert process.killed is False
    assert controller.status().state == "idle"


def test_pause_kills_when_terminate_times_out() -> None:
    process = FakeProcess(exit_code=None, exits_on_terminate=False)
    controller = WorkerController(FakeSpawner([process]), COMMAND)
    controller.start()

    controller.pause()

    assert process.terminated is True
    assert process.killed is True
    assert controller.status().state == "idle"


def test_pause_is_noop_when_idle() -> None:
    spawner = FakeSpawner()
    controller = WorkerController(spawner, COMMAND)

    controller.pause()

    assert spawner.calls == []
    assert controller.status().state == "idle"


def test_resume_starts_a_new_process_after_pause() -> None:
    first = FakeProcess(exit_code=None)
    second = FakeProcess(exit_code=None)
    spawner = FakeSpawner([first, second])
    controller = WorkerController(spawner, COMMAND)
    controller.start()
    controller.pause()

    controller.resume()

    assert len(spawner.calls) == 2
    assert controller.status().state == "running"


def test_index_command_uses_current_python() -> None:
    assert index_command() == [sys.executable, "-m", "pixelpal.setup.job_main"]


def test_real_spawner_creates_the_log_folder_when_it_is_missing(tmp_path: Path) -> None:
    from pixelpal.setup.worker import SubprocessSpawner

    log = tmp_path / "logs" / "worker.log"
    process = SubprocessSpawner(log).start([sys.executable, "-c", "pass"], dict(os.environ))
    assert process.wait(30) == 0 and log.exists()
