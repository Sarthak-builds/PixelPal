from collections.abc import Sequence

from pixelpal.setup.job_main import run_all


def test_scan_runs_before_index_when_both_succeed() -> None:
    seen: list[Sequence[str]] = []

    def run(args: Sequence[str]) -> int:
        seen.append(tuple(args))
        return 0

    assert run_all(run) == 0
    assert seen == [("scan",), ("index",)]


def test_index_is_skipped_and_code_returned_when_scan_fails() -> None:
    seen: list[Sequence[str]] = []

    def run(args: Sequence[str]) -> int:
        seen.append(tuple(args))
        return 3

    assert run_all(run) == 3
    assert seen == [("scan",)]
