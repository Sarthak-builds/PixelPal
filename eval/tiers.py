"""Tier runs behind `pp eval` (spec 09, ticket 9.7; ADR 0016).

Tier 2 is the CI smoke: one seed, small counts, synthetic data, under 10 minutes. Tier 3 is the
owner's full run: all seeds, all questions, and the scale check. Tier 4 is not built. The report
is checked for names, paths, document numbers and photo ids before it leaves this module.
"""

import math
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from eval.documents_eval import run_documents
from eval.facts_eval import run as run_facts
from eval.gates import GateResult, check_gates, load_gates
from eval.generator.questions import EVAL_SEEDS
from eval.places_episodes_eval import run as run_places
from eval.run_arms import run_eval
from eval.runs import assert_clean_report, markdown_table
from eval.safety_eval import SafetyResult, run_safety
from eval.scale import STANDARD_SIZES, ScaleResult, run_scale

PHOTOS = 500  # the synthetic world size for the who_with check (ADR 0016)


@dataclass(frozen=True)
class TierResult:
    metrics: dict[str, float]
    gates: list[GateResult]
    report: str
    passed: bool


class TierRunner(Protocol):
    def __call__(self, tier: int, *, seed: int, out_dir: Path | None) -> TierResult: ...


@dataclass(frozen=True)
class Profile:
    seeds: tuple[int, ...]
    entities: int  # cards per document run
    max_per_category: int | None  # None: every question
    scale: bool


def _mean(values: Sequence[float]) -> float | None:
    clean = [v for v in values if not math.isnan(v)]
    return sum(clean) / len(clean) if clean else None


def _put(metrics: dict[str, float], name: str, value: float | None) -> None:
    # A missing value stays out of the dict, so the gate reports it as `not measured`.
    if value is not None and not math.isnan(value):
        metrics[name] = value


def _boundary(seeds: tuple[int, ...]) -> float | None:
    return _mean([r.database.f1 for r in run_places(seeds)])


def _document_f1(seeds: tuple[int, ...], entities: int) -> float | None:
    scores = []
    for seed in seeds:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            scores.append(run_documents(Path(tmp), seed, entities, "easy", "fake").macro)
    return _mean(scores)


def _fact_junk(seeds: tuple[int, ...]) -> float | None:
    """Pooled over seeds: 1 - correct / derived, for visits and companions together."""
    derived = correct = 0
    for result in run_facts(seeds):
        for score in (result.visits, result.companions):
            derived += score.derived
            correct += score.correct
    return None if derived == 0 else 1.0 - correct / derived


def _safety(seeds: tuple[int, ...]) -> tuple[float | None, float, float] | None:
    results: list[SafetyResult] = [run_safety(seed) for seed in seeds]
    if not results:
        return None
    coverage = [r.provenance_coverage for r in results]
    return (
        _mean(coverage),
        float(sum(r.raw_id_numbers for r in results)),
        float(sum(r.forget_residue_tables for r in results)),
    )


def _who_with(profile: Profile) -> float | None:
    result = run_eval(seeds=profile.seeds, photos=PHOTOS, max_per_category=profile.max_per_category)
    return result.test_means.get("A5", {}).get("who_with")


def _measure(profile: Profile) -> dict[str, float]:
    metrics: dict[str, float] = {}
    _put(metrics, "boundary_f1", _boundary(profile.seeds))
    _put(metrics, "document_f1", _document_f1(profile.seeds, profile.entities))
    _put(metrics, "fact_junk_rate", _fact_junk(profile.seeds))
    safety = _safety(profile.seeds)
    if safety is not None:
        _put(metrics, "provenance_coverage", safety[0])
        _put(metrics, "raw_id_numbers", safety[1])
        _put(metrics, "forget_residue_tables", safety[2])
    _put(metrics, "who_with_a5", _who_with(profile))
    return metrics


def _metric_rows(metrics: dict[str, float]) -> list[list[object]]:
    return [[name, f"{value:.3f}"] for name, value in sorted(metrics.items())]


def _scale_rows(results: list[ScaleResult]) -> list[list[object]]:
    return [
        [r.photos, f"{r.query_p50_ms:.1f}", f"{r.query_p95_ms:.1f}", f"{r.vector_p95_ms:.1f}"]
        for r in results
    ]


def _report(
    tier: int,
    profile: Profile,
    metrics: dict[str, float],
    elapsed: float,
    scale: list[ScaleResult] | None,
) -> str:
    kind = "CI smoke" if tier == 2 else "owner, full"
    lines = [
        f"# Phase 09 eval, tier {tier} ({kind}, synthetic data)",
        "",
        f"- seeds: {', '.join(str(s) for s in profile.seeds)}",
        f"- elapsed_seconds: {elapsed:.1f}",
        "",
        markdown_table(["Metric", "Value"], _metric_rows(metrics)),
    ]
    if scale is not None:
        table = markdown_table(
            ["Photos", "Query p50 ms", "Query p95 ms", "Vector p95 ms"], _scale_rows(scale)
        )
        lines += ["", "## Scale (injected vectors, not real photos)", "", table]
    return "\n".join(lines) + "\n"


def run_tier(tier: int, *, seed: int = 1, out_dir: Path | None = None) -> TierResult:
    if tier not in (2, 3):
        raise ValueError(f"tier {tier} is not built")
    started = time.perf_counter()
    profile = _profile(tier, seed)
    metrics = _measure(profile)
    scale = run_scale(STANDARD_SIZES, seed) if profile.scale else None
    elapsed = time.perf_counter() - started
    report = _report(tier, profile, metrics, elapsed, scale)
    gates = check_gates(metrics, load_gates())
    assert_clean_report(report)
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"eval-tier{tier}.md").write_text(report, encoding="utf-8", newline="\n")
    return TierResult(metrics, gates, report, all(g.passed for g in gates))


def _profile(tier: int, seed: int) -> Profile:
    if tier == 2:
        return Profile(seeds=(seed,), entities=10, max_per_category=20, scale=False)
    return Profile(seeds=EVAL_SEEDS, entities=40, max_per_category=None, scale=True)
