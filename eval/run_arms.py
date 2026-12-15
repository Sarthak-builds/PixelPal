"""Run arms A0, A1, A3 to A5 on synthetic worlds, score each question, and test the hypotheses.

Method: ADR 0016. Hypotheses: docs/eval-reports/09-hypotheses.md (H2 to H6; H1 was removed by
ADR 0024).
Verdicts use the TEST split only. Dev scores are kept in the run records, never in a verdict.
Data is synthetic: no photo id, name, or path reaches the report or the run records.

Run: uv run python -m eval.run_arms --seeds 1 --max-per-category 20 --photos 300 --out DIR
"""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from eval.arms import ARMS, ArmConfig, run_question
from eval.generator.questions import (
    CATEGORIES,
    EVAL_PERSONAS,
    EVAL_SEEDS,
    Question,
    all_questions,
    split_questions,
)
from eval.generator.world import World, generate_world
from eval.metrics.bootstrap import bootstrap_diff, interval_above_zero
from eval.runs import RunRecord, assert_clean_report, git_sha, markdown_table, write_run
from eval.scoring import score_answer
from eval.world_db import NOW, build_world_db

Key = tuple[str, str]  # (arm name, question_id)
BOOTSTRAP_SEED = 1
RESAMPLES = 10_000
ABSOLUTE_THRESHOLD = 0.9
SYNTHETIC_TIER = 0  # tier 0 is the synthetic world; real-data tiers are not run here
# (hypothesis, arm that must be better, arm it is compared with, category)
PAIRED_HYPOTHESES = (
    ("H2", "A3", "A2", "who_with"),  # A2 was removed (ADR 0024): H2 is not measured until redefined
    ("H3", "A5", "A1", "count"),
    ("H4", "A5", "A1", "when_last"),
)
# (hypothesis, arm, category): the test-split mean must reach ABSOLUTE_THRESHOLD
ABSOLUTE_HYPOTHESES = (("H5", "A5", "abstention"), ("H6", "A5", "knowledge_update"))


@dataclass(frozen=True)
class Verdict:
    name: str
    arms: str
    category: str
    mean_diff: float | None  # the mean of the test scores (the absolute hypotheses)
    low: float | None
    high: float | None
    holds: bool | None  # None: not measured (no test question, or an arm was not run)


@dataclass(frozen=True)
class EvalResult:
    seeds: tuple[int, ...]
    arms: tuple[str, ...]
    photos: int
    max_per_category: int | None
    question_ids: tuple[str, ...]  # every scored question, dev and test
    categories: dict[str, str] = field(default_factory=dict)  # question_id -> category
    seed_of: dict[str, int] = field(default_factory=dict)  # question_id -> world seed
    test_ids: frozenset[str] = frozenset()
    scores: dict[Key, float] = field(default_factory=dict)
    abstained: dict[Key, bool] = field(default_factory=dict)
    test_means: dict[str, dict[str, float | None]] = field(default_factory=dict)  # arm -> cat
    dev_means: dict[str, dict[str, float | None]] = field(default_factory=dict)
    verdicts: dict[str, Verdict] = field(default_factory=dict)
    parse_rate: dict[str, float | None] = field(default_factory=dict)  # category, A5


def _arm_configs(arms: Sequence[str]) -> list[ArmConfig]:
    unknown = [name for name in arms if name not in ARMS]
    if unknown:
        raise ValueError(f"unknown arm name: {', '.join(unknown)}")
    return [ARMS[name] for name in arms]


def _select(questions: Sequence[Question], per_category: int | None) -> list[Question]:
    """Every question, or N per category spread evenly over the sorted question_id order.

    Spread, not first N: the first N share a few split keys and could leave the test split empty.
    """
    if per_category is None:
        return sorted(questions, key=lambda q: q.question_id)
    chosen: list[Question] = []
    for category in CATEGORIES:
        ordered = sorted((q for q in questions if q.category == category), key=_by_id)
        chosen.extend(_spread(ordered, per_category))
    return chosen


def _spread(ordered: list[Question], count: int) -> list[Question]:
    if len(ordered) <= count:
        return ordered
    return [ordered[i * len(ordered) // count] for i in range(count)]


def _by_id(question: Question) -> str:
    return question.question_id


def _score_arm(
    world: World, arm: ArmConfig, questions: Sequence[Question]
) -> tuple[dict[Key, float], dict[Key, bool]]:
    """Build one DB for the arm, answer every question, and score each answer."""
    conn = build_world_db(world, populate=arm.populate)
    try:
        scores: dict[Key, float] = {}
        abstained: dict[Key, bool] = {}
        for question in questions:
            answer = run_question(conn, arm, question.text, now=NOW)
            key = (arm.name, question.question_id)
            scores[key] = score_answer(question, answer)
            abstained[key] = answer.abstained
        return scores, abstained
    finally:
        conn.close()


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _category_means(
    scores: dict[Key, float], arm: str, ids_by_category: dict[str, list[str]]
) -> dict[str, float | None]:
    return {
        category: _mean([scores[(arm, qid)] for qid in ids])
        for category, ids in ids_by_category.items()
    }


def _ids_by_category(questions: Sequence[Question]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {category: [] for category in CATEGORIES}
    for question in questions:
        grouped[question.category].append(question.question_id)
    return grouped


def _paired_verdict(
    name: str,
    better: str,
    worse: str,
    category: str,
    result: EvalResult,
    test_ids: list[str],
) -> Verdict:
    label = f"{better} over {worse}"
    if not test_ids or better not in result.arms or worse not in result.arms:
        return Verdict(name, label, category, None, None, None, None)
    a = [result.scores[(better, qid)] for qid in test_ids]
    b = [result.scores[(worse, qid)] for qid in test_ids]
    boot = bootstrap_diff(a, b, seed=BOOTSTRAP_SEED, resamples=RESAMPLES)
    return Verdict(
        name, label, category, boot.mean_diff, boot.low, boot.high, interval_above_zero(boot)
    )


def _absolute_verdict(
    name: str, arm: str, category: str, result: EvalResult, test_ids: list[str]
) -> Verdict:
    values = [result.scores[(arm, qid)] for qid in test_ids] if arm in result.arms else []
    mean = _mean(values)
    holds = None if mean is None else mean >= ABSOLUTE_THRESHOLD
    return Verdict(name, arm, category, mean, None, None, holds)


def _verdicts(result: EvalResult, test_by_cat: dict[str, list[str]]) -> dict[str, Verdict]:
    verdicts: dict[str, Verdict] = {}
    for name, better, worse, category in PAIRED_HYPOTHESES:
        found = test_by_cat.get(category, [])
        verdicts[name] = _paired_verdict(name, better, worse, category, result, found)
    for name, arm, category in ABSOLUTE_HYPOTHESES:
        found = test_by_cat.get(category, [])
        verdicts[name] = _absolute_verdict(name, arm, category, result, found)
    return verdicts


def _parse_rate(result: EvalResult) -> dict[str, float | None]:
    """Share of questions where the A5 answer is not abstained. Abstention is left out."""
    rates: dict[str, float | None] = {}
    for category in CATEGORIES:
        if category == "abstention":
            continue
        ids = [qid for qid in result.question_ids if result.categories[qid] == category]
        flags = [
            not result.abstained[("A5", qid)] for qid in ids if ("A5", qid) in result.abstained
        ]
        rates[category] = _mean([1.0 if flag else 0.0 for flag in flags])
    return rates


def _score_world(
    seed: int, world: World, chosen: list[ArmConfig], per_category: int | None
) -> tuple[list[Question], dict[Key, float], dict[Key, bool]]:
    questions = _select(all_questions([world], [seed]), per_category)
    scores: dict[Key, float] = {}
    abstained: dict[Key, bool] = {}
    for arm in chosen:
        arm_scores, arm_abstained = _score_arm(world, arm, questions)
        scores.update(arm_scores)
        abstained.update(arm_abstained)
    return questions, scores, abstained


def run_eval(
    *,
    seeds: Sequence[int] = EVAL_SEEDS,
    arms: Sequence[str] = tuple(ARMS),
    photos: int = 500,
    max_per_category: int | None = None,
    out_dir: Path | None = None,
) -> EvalResult:
    chosen = _arm_configs(arms)
    questions: list[Question] = []
    scores: dict[Key, float] = {}
    abstained: dict[Key, bool] = {}
    for seed in seeds:
        world = generate_world(seed, photos=photos, personas=EVAL_PERSONAS)
        found, seed_scores, seed_abstained = _score_world(seed, world, chosen, max_per_category)
        questions.extend(found)
        scores.update(seed_scores)
        abstained.update(seed_abstained)
    dev, test = split_questions(questions)
    test_by_cat = _ids_by_category(test)
    result = EvalResult(
        seeds=tuple(seeds),
        arms=tuple(arms),
        photos=photos,
        max_per_category=max_per_category,
        question_ids=tuple(sorted(q.question_id for q in questions)),
        categories={q.question_id: q.category for q in questions},
        seed_of={q.question_id: q.world_seed for q in questions},
        test_ids=frozenset(q.question_id for q in test),
        scores=scores,
        abstained=abstained,
    )
    names = [arm.name for arm in chosen]
    test_means = {n: _category_means(scores, n, test_by_cat) for n in names}
    dev_means = {n: _category_means(scores, n, _ids_by_category(dev)) for n in names}
    result = replace(result, test_means=test_means, dev_means=dev_means)
    result = replace(result, verdicts=_verdicts(result, test_by_cat))
    result = replace(result, parse_rate=_parse_rate(result))
    if out_dir is not None:
        _write_records(result, out_dir)
    return result


def _write_records(result: EvalResult, out_dir: Path) -> None:
    """One run record per arm. A multi-seed run stores seed 0, since a record holds one seed."""
    seed = result.seeds[0] if len(result.seeds) == 1 else 0
    sha = git_sha()
    started = datetime.now(UTC).isoformat()
    for arm in result.arms:
        metrics = _record_metrics(result, arm)
        lines = [_line(result, arm, qid) for qid in result.question_ids]
        record = RunRecord(sha, seed, SYNTHETIC_TIER, arm, started, metrics)
        write_run(record, lines, out_dir)


def _record_metrics(result: EvalResult, arm: str) -> dict[str, float]:
    metrics: dict[str, float] = {}
    for prefix, table in (("test", result.test_means), ("dev", result.dev_means)):
        for category, value in table.get(arm, {}).items():
            if value is not None:
                metrics[f"{prefix}_{category}"] = value
    return metrics


def _line(result: EvalResult, arm: str, question_id: str) -> dict[str, object]:
    score = result.scores[(arm, question_id)]
    return {
        "category": result.categories[question_id],
        "question_id": question_id,
        "score": score,
        "correct": score >= 1.0,
    }


def _cell(value: float | None) -> str:
    return "not measured" if value is None else f"{value:.3f}"


def _yes_no(holds: bool | None) -> str:
    if holds is None:
        return "not measured"
    return "yes" if holds else "no"


def _interval(verdict: Verdict) -> str:
    if verdict.low is None or verdict.high is None:
        return "not applicable"
    return f"[{verdict.low:.3f}, {verdict.high:.3f}]"


def _command(result: EvalResult) -> str:
    seeds = " ".join(str(seed) for seed in result.seeds)
    command = (
        f"uv run python -m eval.run_arms --seeds {seeds} --arms {' '.join(result.arms)}"
        f" --photos {result.photos}"
    )
    if result.max_per_category is not None:
        command += f" --max-per-category {result.max_per_category}"
    return command


def _arm_table(result: EvalResult) -> str:
    headers = ["arm", *CATEGORIES]
    rows: list[list[object]] = [
        [arm, *(_cell(result.test_means[arm][c]) for c in CATEGORIES)] for arm in result.arms
    ]
    counts = [sum(1 for qid in result.test_ids if result.categories[qid] == c) for c in CATEGORIES]
    rows.append(["test questions", *counts])
    return markdown_table(headers, rows)


def _hypothesis_table(result: EvalResult) -> str:
    headers = ["hypothesis", "arms", "category", "mean difference", "95% interval", "holds"]
    rows: list[list[object]] = []
    for name in (f"H{n}" for n in range(2, 7)):
        verdict = result.verdicts[name]
        rows.append(
            [
                name,
                verdict.arms,
                verdict.category,
                _cell(verdict.mean_diff),
                _interval(verdict),
                _yes_no(verdict.holds),
            ]
        )
    return markdown_table(headers, rows)


def _parse_table(result: EvalResult) -> str:
    rows: list[list[object]] = []
    for category, rate in result.parse_rate.items():
        count = sum(1 for qid in result.question_ids if result.categories[qid] == category)
        rows.append([category, _cell(rate), count])
    return markdown_table(["category", "parse rate (A5 not abstained)", "questions"], rows)


def _goal4_line(result: EvalResult) -> str:
    h3, h4 = result.verdicts["H3"].holds, result.verdicts["H4"].holds
    holds = h3 is True and h4 is True
    verdict = "holds" if holds else "does not hold"
    return (
        f"Goal 4 {verdict}. It holds only if H3 and H4 both hold"
        f" (H3: {_yes_no(h3)}, H4: {_yes_no(h4)})."
    )


def format_report(result: EvalResult) -> str:
    parts = [
        "# Phase 09 arm run (synthetic data)",
        f"- git sha: {git_sha()}",
        f"- seeds: {', '.join(str(s) for s in result.seeds)}",
        f"- command: `{_command(result)}`",
        "",
        "## Test-split mean score per arm and category",
        _arm_table(result),
        "## Hypotheses (test split; H5 and H6 are mean score at least 0.9)",
        _hypothesis_table(result),
        _goal4_line(result),
        "",
        "## Parse rate (share of questions the A5 pipeline answered, abstention excluded)",
        _parse_table(result),
        "## Caveats",
        "- Synthetic data only. No result here is a real-gallery result.",
        "- FakeEmbedder: the vector arm A1 is near chance.",
        "- A2 was removed (ADR 0024), so H2 (A3 over A2) is not measured.",
        "- A low parse rate means the pipeline did not read the question.",
        "  It is not an answer score.",
        "- Test sets are small. Wide intervals are expected.",
        "",
        "## Not measured (real-data tiers)",
        markdown_table(
            ["tier", "measure", "value"],
            [
                ["real gallery", "quality of H2 to H6", "not measured"],
                ["real-model faces", "who-with Jaccard", "not measured"],
            ],
        ),
    ]
    text = "\n".join(parts)
    assert_clean_report(text)
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=list(EVAL_SEEDS))
    parser.add_argument("--arms", nargs="+", default=list(ARMS))
    parser.add_argument("--photos", type=int, default=500)
    parser.add_argument("--max-per-category", type=int, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    result = run_eval(
        seeds=args.seeds,
        arms=args.arms,
        photos=args.photos,
        max_per_category=args.max_per_category,
        out_dir=args.out,
    )
    print(format_report(result))  # noqa: T201 - a command-line tool, not src/


if __name__ == "__main__":
    main()
