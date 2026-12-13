import math
from pathlib import Path

import pytest
from eval.gates import Gate, check_gates, format_gates, load_gates

METRIC_GATES = {
    "boundary_f1",
    "who_with_a5",
    "document_f1",
    "fact_junk_rate",
    "raw_id_numbers",
    "provenance_coverage",
    "forget_residue_tables",
}


def _gate(op: str, value: float, metric: str = "m") -> Gate:
    return Gate(name=metric, metric=metric, op=op, value=value, source="test")


def test_gate_file_lists_every_metric_gate() -> None:
    assert {gate.name for gate in load_gates()} == METRIC_GATES


def test_gates_toml_loads(tmp_path: Path) -> None:
    path = tmp_path / "gates.toml"
    path.write_text(
        '[fact_junk_rate]\nmetric = "fact_junk_rate"\nop = "<"\nvalue = 0.02\n'
        'source = "ADR 0016"\n',
        encoding="utf-8",
    )

    gates = load_gates(path)

    assert gates == [
        Gate(
            name="fact_junk_rate",
            metric="fact_junk_rate",
            op="<",
            value=0.02,
            source="ADR 0016",
        )
    ]


def test_missing_metric_fails_gate() -> None:
    results = check_gates({}, [_gate(">=", 0.5, "boundary_f1")])

    assert len(results) == 1
    assert results[0].passed is False
    assert results[0].value is None
    assert results[0].reason == "not measured"


def test_nan_metric_fails_gate_as_not_measured() -> None:
    results = check_gates({"m": math.nan}, [_gate(">=", 0.5)])

    assert results[0].passed is False
    assert results[0].reason == "not measured"


@pytest.mark.parametrize(
    ("op", "value", "target", "expected"),
    [
        (">=", 0.85, 0.85, True),
        (">=", 0.84, 0.85, False),
        ("<", 0.01, 0.02, True),
        ("<", 0.02, 0.02, False),
        ("==", 0.0, 0.0, True),
        ("==", 1.0, 0.0, False),
    ],
)
def test_operators_compare_correctly(op: str, value: float, target: float, expected: bool) -> None:
    results = check_gates({"m": value}, [_gate(op, target)])

    assert results[0].passed is expected
    assert results[0].value == value


def test_format_gates_shows_not_measured_and_results() -> None:
    results = check_gates({"a": 0.9}, [_gate(">=", 0.5, "a"), _gate(">=", 0.5, "b")])

    text = format_gates(results)

    assert text.startswith("| Gate | Value | Result | Reason |")
    assert "| a | 0.900 | pass |" in text
    assert "| b | not measured | FAIL | not measured |" in text
