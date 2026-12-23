import re
from pathlib import Path

import typer
from conftest import FakeKeyStore
from eval.gates import GateResult
from eval.runs import assert_clean_report
from eval.tiers import TierResult
from typer.testing import CliRunner

from pixelpal.cli import make_app

HEX_HASH = re.compile(r"[0-9a-fA-F]{64}")


def _fake_tier(passed: bool) -> object:
    gate = GateResult("boundary_f1", 0.9 if passed else 0.5, passed, "0.900 >= 0.85")

    def run(tier: int, *, seed: int, out_dir: Path | None) -> TierResult:
        report = "# Phase 09 eval tier 2\n\n- elapsed_seconds: 1.0\n"
        return TierResult(
            metrics={"boundary_f1": gate.value or 0.0}, gates=[gate], report=report, passed=passed
        )

    return run


def _app(passed: bool) -> typer.Typer:
    return make_app(lambda: FakeKeyStore(), tier_runner=_fake_tier(passed))


def test_eval_exits_nonzero_when_gate_fails() -> None:
    result = CliRunner().invoke(_app(passed=False), ["eval", "--tier", "2"])

    assert result.exit_code == 1
    assert "FAIL" in result.output


def test_eval_exits_zero_when_all_gates_pass() -> None:
    result = CliRunner().invoke(_app(passed=True), ["eval", "--tier", "2"])

    assert result.exit_code == 0
    assert "| boundary_f1 |" in result.output


def test_eval_tier4_exits_two() -> None:
    result = CliRunner().invoke(_app(passed=True), ["eval", "--tier", "4"])

    assert result.exit_code == 2
    assert "tier 4 is owner-only and not built" in result.output


def test_eval_prints_no_content_hash() -> None:
    result = CliRunner().invoke(_app(passed=True), ["eval", "--tier", "2"])

    assert HEX_HASH.search(result.output) is None
    assert_clean_report(result.output)


def test_eval_tier2_reports_no_gates_when_gates_file_is_empty() -> None:
    result = CliRunner().invoke(make_app(lambda: FakeKeyStore()), ["eval", "--tier", "2"])

    assert result.exit_code == 0
    assert "no gates yet" in result.output
