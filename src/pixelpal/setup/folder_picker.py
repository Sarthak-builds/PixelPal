"""Native folder picker (spec 12, ticket 12.7).

tkinter dialogs can fail when opened from a worker thread ("main thread is not in main
loop"). So the dialog runs in a short-lived child process with its own Tk root. The child
prints only the chosen path. The initial folder comes in through an environment variable,
never inside the script text, so no path is ever string-formatted into code.
"""

import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

PICK_TIMEOUT_S = 300.0
INITIAL_ENV = "PP_PICKER_INITIAL"

PICKER_SCRIPT = """
import os
import tkinter
from tkinter import filedialog

root = tkinter.Tk()
root.withdraw()
root.attributes('-topmost', True)
initial = os.environ.get('PP_PICKER_INITIAL') or None
chosen = filedialog.askdirectory(initialdir=initial)
root.destroy()
if chosen:
    print(chosen)
"""


@dataclass(frozen=True)
class RunResult:
    """Exit code and captured stdout of the picker child process."""

    returncode: int
    stdout: str


class Runner(Protocol):
    """Runs a child process. The real one is OsRunner; tests use a fake."""

    def run(self, args: Sequence[str], env: Mapping[str, str], timeout: float) -> RunResult: ...


class FolderPicker(Protocol):
    """Asks the owner for a folder. Returns None when the owner cancels."""

    def pick(self, initial: Path | None = None) -> Path | None: ...


class OsRunner:
    """Runs a child process with subprocess. No shell, so arguments are never parsed."""

    def run(self, args: Sequence[str], env: Mapping[str, str], timeout: float) -> RunResult:
        # On Windows, stop the child from opening a console window next to the dialog.
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        completed = subprocess.run(
            list(args),
            env=dict(env),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=flags,
        )
        return RunResult(returncode=completed.returncode, stdout=completed.stdout)


def normalise(path: Path) -> Path:
    """Resolve to an absolute path. Path objects already drop any trailing separator."""
    return path.resolve()


class SubprocessFolderPicker:
    """FolderPicker that shows the native dialog in a child process."""

    def __init__(
        self,
        runner: Runner | None = None,
        is_dir: Callable[[Path], bool] = Path.is_dir,
    ) -> None:
        self._runner: Runner = runner if runner is not None else OsRunner()
        self._is_dir = is_dir

    def pick(self, initial: Path | None = None) -> Path | None:
        try:
            result = self._runner.run(
                [sys.executable, "-c", PICKER_SCRIPT],
                _child_env(initial),
                PICK_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            return None
        if result.returncode != 0:
            return None
        text = result.stdout.strip()
        if not text:
            return None
        chosen = normalise(Path(text))
        if not self._is_dir(chosen):
            return None
        return chosen


def _child_env(initial: Path | None) -> dict[str, str]:
    """Copy the environment and set the initial folder. Drops any inherited value."""
    env = {key: value for key, value in os.environ.items() if key != INITIAL_ENV}
    if initial is not None:
        env[INITIAL_ENV] = str(initial)
    return env
