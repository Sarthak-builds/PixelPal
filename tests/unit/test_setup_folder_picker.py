"""Tests for the native folder picker (spec 12, ticket 12.7).

The real dialog runs in a child process, so these tests use a fake Runner and never open Tk.
"""

import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from pixelpal.setup.folder_picker import (
    PICKER_SCRIPT,
    RunResult,
    SubprocessFolderPicker,
    normalise,
)


class FakeRunner:
    """Returns a canned result or raises a canned error, and records each call."""

    def __init__(
        self,
        returncode: int = 0,
        stdout: str = "",
        error: Exception | None = None,
    ) -> None:
        self._returncode = returncode
        self._stdout = stdout
        self._error = error
        self.calls: list[tuple[tuple[str, ...], dict[str, str], float]] = []

    def run(self, args: Sequence[str], env: Mapping[str, str], timeout: float) -> RunResult:
        self.calls.append((tuple(args), dict(env), timeout))
        if self._error is not None:
            raise self._error
        return RunResult(returncode=self._returncode, stdout=self._stdout)


def _always_dir(path: Path) -> bool:
    return True


def _never_dir(path: Path) -> bool:
    return False


def test_pick_returns_directory_when_runner_prints_a_path() -> None:
    runner = FakeRunner(stdout="C:\\Photos\\Holiday\n")
    picker = SubprocessFolderPicker(runner=runner, is_dir=_always_dir)

    chosen = picker.pick()

    assert chosen == normalise(Path("C:\\Photos\\Holiday"))


def test_pick_returns_none_when_user_cancels() -> None:
    runner = FakeRunner(returncode=0, stdout="")
    picker = SubprocessFolderPicker(runner=runner, is_dir=_always_dir)

    assert picker.pick() is None


def test_pick_returns_none_when_runner_fails() -> None:
    runner = FakeRunner(returncode=1, stdout="C:\\Photos\n")
    picker = SubprocessFolderPicker(runner=runner, is_dir=_always_dir)

    assert picker.pick() is None


def test_pick_returns_none_when_path_is_not_a_directory() -> None:
    runner = FakeRunner(stdout="C:\\Photos\\notes.txt\n")
    picker = SubprocessFolderPicker(runner=runner, is_dir=_never_dir)

    assert picker.pick() is None


def test_initial_folder_goes_through_environment_only() -> None:
    runner = FakeRunner(stdout="")
    picker = SubprocessFolderPicker(runner=runner, is_dir=_always_dir)

    picker.pick(initial=Path("D:\\Pictures"))

    args, env, _timeout = runner.calls[0]
    assert env["PP_PICKER_INITIAL"] == str(Path("D:\\Pictures"))
    assert not any("Pictures" in arg for arg in args)


def test_script_has_no_string_formatting_of_paths() -> None:
    assert "{" not in PICKER_SCRIPT
    assert "%s" not in PICKER_SCRIPT
    assert "format(" not in PICKER_SCRIPT


def test_pick_returns_none_when_runner_times_out() -> None:
    error = subprocess.TimeoutExpired(cmd="picker", timeout=300.0)
    runner = FakeRunner(error=error)
    picker = SubprocessFolderPicker(runner=runner, is_dir=_always_dir)

    assert picker.pick() is None


def test_pick_runs_current_python_with_picker_script() -> None:
    runner = FakeRunner(stdout="")
    picker = SubprocessFolderPicker(runner=runner, is_dir=_always_dir)

    picker.pick()

    args, _env, _timeout = runner.calls[0]
    assert args == (sys.executable, "-c", PICKER_SCRIPT)
