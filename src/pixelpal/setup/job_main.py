"""The indexing job the wizard starts in its own process: scan, then index (spec 12).

It calls the same CLI commands a person would, so there is one code path. Pause kills the process;
interrupted jobs go back to the queue the next time (`pixelpal.ingest.jobs.reset_stale`).
"""

import sys
from collections.abc import Callable, Sequence

from pixelpal.cli import app

COMMANDS: tuple[tuple[str, ...], ...] = (("scan",), ("index",))
Runner = Callable[[Sequence[str]], int]


def run_cli(args: Sequence[str]) -> int:
    """Run one `pp` command in this process. Returns its exit code (0 is success)."""
    try:
        code = app(list(args), standalone_mode=False)
    except SystemExit as stop:
        return int(stop.code) if isinstance(stop.code, int) else 1
    return int(code) if isinstance(code, int) else 0


def run_all(run: Runner = run_cli) -> int:
    """Run scan then index. Stops at the first command that fails and returns its code."""
    for command in COMMANDS:
        code = run(command)
        if code != 0:
            return code
    return 0


if __name__ == "__main__":
    sys.exit(run_all())
