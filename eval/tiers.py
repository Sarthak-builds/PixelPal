"""Tier runs behind `pp eval` (ADR 0016).

Tier 2 is the CI run, tier 3 the owner's full run. No metric is measured yet: the file-memory
measures and their gates arrive in phases 17 to 20. The report is checked before it leaves.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from eval.gates import GateResult, check_gates, load_gates
from eval.runs import assert_clean_report


@dataclass(frozen=True)
class TierResult:
    metrics: dict[str, float]
    gates: list[GateResult]
    report: str
    passed: bool


class TierRunner(Protocol):
    def __call__(self, tier: int, *, seed: int, out_dir: Path | None) -> TierResult: ...


def run_tier(tier: int, *, seed: int = 1, out_dir: Path | None = None) -> TierResult:
    if tier not in (2, 3):
        raise ValueError(f"tier {tier} is not built")
    metrics: dict[str, float] = {}
    gates = check_gates(metrics, load_gates())
    status = "" if gates else "no gates yet\n"
    report = f"# Eval, tier {tier}\n\n- seed: {seed}\n\n{status}"
    assert_clean_report(report)
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"eval-tier{tier}.md").write_text(report, encoding="utf-8", newline="\n")
    return TierResult(metrics, gates, report, all(g.passed for g in gates))
