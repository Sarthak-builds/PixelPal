"""Gates: the targets a tier run must meet (ADR 0016; spec 09, ticket 9.9).

The targets live in `eval/gates.toml`. A gate never changes to make a run pass. A metric that
was not measured fails its gate.
"""

import math
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path(__file__).with_name("gates.toml")
NOT_MEASURED = "not measured"

_OPS: dict[str, Callable[[float, float], bool]] = {
    ">=": lambda value, target: value >= target,
    "<": lambda value, target: value < target,
    "==": lambda value, target: value == target,
}


@dataclass(frozen=True)
class Gate:
    name: str
    metric: str
    op: str
    value: float
    source: str


@dataclass(frozen=True)
class GateResult:
    name: str
    value: float | None
    passed: bool
    reason: str


def load_gates(path: Path | None = None) -> list[Gate]:
    with (path or DEFAULT_PATH).open("rb") as handle:
        table = tomllib.load(handle)
    gates = []
    for name, fields in table.items():
        if fields["op"] not in _OPS:
            raise ValueError(f"gate {name} has an unknown operator")
        gates.append(
            Gate(
                name=name,
                metric=str(fields["metric"]),
                op=str(fields["op"]),
                value=float(fields["value"]),
                source=str(fields["source"]),
            )
        )
    return gates


def _check_one(metrics: Mapping[str, float], gate: Gate) -> GateResult:
    value = metrics.get(gate.metric)
    if value is None or math.isnan(value):
        return GateResult(gate.name, None, False, NOT_MEASURED)
    passed = _OPS[gate.op](value, gate.value)
    return GateResult(gate.name, value, passed, f"{value:.3f} {gate.op} {gate.value:g}")


def check_gates(metrics: Mapping[str, float], gates: Sequence[Gate]) -> list[GateResult]:
    return [_check_one(metrics, gate) for gate in gates]


def format_gates(results: Sequence[GateResult]) -> str:
    lines = ["| Gate | Value | Result | Reason |", "|---|---|---|---|"]
    for r in results:
        value = NOT_MEASURED if r.value is None else f"{r.value:.3f}"
        verdict = "pass" if r.passed else "FAIL"
        lines.append(f"| {r.name} | {value} | {verdict} | {r.reason} |")
    return "\n".join(lines)
