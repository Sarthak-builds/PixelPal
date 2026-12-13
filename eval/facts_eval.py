"""Fact precision and provenance coverage on the synthetic gallery (ADR 0016; spec 06).

Layers are tested apart: the gallery plan injects people and places as observations, then the
real episode segmenter and the real fact step run. The truth comes from the plan only.
Real-gallery numbers stay `not measured`.

Run: uv run python -m eval.facts_eval --out docs/eval-reports/06-facts-provenance-deletion.md
"""

import argparse
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import sqlcipher3
import sqlite_vec

from eval.generator.gallery import Gallery, generate_gallery
from eval.metrics.facts import FactScore, fact_score
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.episodes import SegmenterConfig
from pixelpal.memory.episodes_persist import resegment
from pixelpal.memory.facts import current_facts
from pixelpal.memory.facts_episodes import derive_episode_facts
from pixelpal.memory.places_rows import rebuild_places
from pixelpal.memory.provenance import uncovered_facts

SEEDS = (1, 2, 3)
NOW = "2026-12-31T00:00:00Z"
OWNER = "p_owner"  # the owner takes the photos: in no photo, so never a companion


@dataclass(frozen=True)
class SeedResult:
    seed: int
    visits: FactScore
    companions: FactScore
    uncovered: int
    facts: int


def truth_episodes(gallery: Gallery) -> list[list[str]]:
    """Camera photo ids per true episode: a new one starts at each true boundary."""
    episodes: list[list[str]] = [[]]
    bounds = list(gallery.boundaries)
    for photo in gallery.photos:
        if not photo.camera:
            continue
        while bounds and photo.taken_at_utc >= bounds[0]:
            bounds.pop(0)
            episodes.append([])
        episodes[-1].append(photo.content_id)
    return [e for e in episodes if e]


def true_facts(gallery: Gallery) -> tuple[set[str], set[str]]:
    """Visits: a POI in at least 2 true episodes. Companions: a person in 3+ episodes, 2+ days."""
    by_id = {p.content_id: p for p in gallery.photos}
    poi_eps: dict[str, set[int]] = {}
    person_eps: dict[str, set[int]] = {}
    person_days: dict[str, set[str]] = {}
    for index, episode in enumerate(truth_episodes(gallery)):
        for content_id in episode:
            poi = gallery.poi_truth.get(content_id)
            if poi is not None:
                poi_eps.setdefault(poi, set()).add(index)
            for person in by_id[content_id].person_ids:
                person_eps.setdefault(person, set()).add(index)
                day = by_id[episode[0]].taken_at_utc.date().isoformat()
                person_days.setdefault(person, set()).add(day)
    visits = {f"visits:{poi}" for poi, eps in poi_eps.items() if len(eps) >= 2}
    companions = {
        f"companion:{person}"
        for person, eps in person_eps.items()
        if len(eps) >= 3 and len(person_days[person]) >= 2
    }
    return visits, companions


def _load(conn: sqlcipher3.Connection, gallery: Gallery) -> dict[int, str]:
    """Insert photos, people, and place observations. Returns person id -> gallery name."""
    names = [OWNER, *sorted({p for ph in gallery.photos for p in ph.person_ids})]
    for index, name in enumerate(names, start=1):
        conn.execute(
            "insert into persons (id, origin, visible, is_self, recorded_at)"
            " values (?, 'model', 1, ?, ?)",
            (index, int(name == OWNER), NOW),
        )
    ids = {name: index for index, name in enumerate(names, start=1)}
    for p in gallery.photos:
        stamp = p.taken_at_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        conn.execute(
            "insert into photos (content_hash, taken_at_utc, time_source, camera_make, gps_lat,"
            " gps_lon, recorded_at) values (?, ?, ?, ?, ?, ?, ?)",
            (p.content_id, stamp, p.time_source, "Acme" if p.camera else None, p.lat, p.lon, NOW),
        )
        for name in p.person_ids:
            conn.execute(
                "insert into face_assignments (content_hash, face_index, person_id, assign_source,"
                " assigned_at) values (?, ?, ?, 'model', ?)",
                (p.content_id, ids[name], ids[name], NOW),
            )
        poi = gallery.poi_truth.get(p.content_id)
        if poi is not None:  # an injected place observation, as the `places` stage would write
            conn.execute(
                "insert into place_candidates values (?, 1, ?, ?, 'cafe', 10.0, 0.9)",
                (p.content_id, poi, poi),
            )
            conn.execute(
                "insert into photo_places (content_hash, poi_key, score) values (?, ?, 0.9)",
                (p.content_id, poi),
            )
    return {index: name for name, index in ids.items()}


def score_seed(seed: int) -> SeedResult:
    gallery = generate_gallery(seed)
    conn = sqlcipher3.connect(":memory:")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    migrate(conn, SQL_DIR / "schema")
    person_names = _load(conn, gallery)
    resegment(conn, SegmenterConfig(), NOW)  # the real segmenter, then the places step
    rebuild_places(conn, NOW)
    derive_episode_facts(conn, now=datetime(2026, 12, 31, tzinfo=UTC))
    places = {f"place:{r[0]}": r[1] for r in conn.execute("select id, poi_key from places")}
    visits: set[str] = set()
    companions: set[str] = set()
    facts = current_facts(conn, at=datetime(2026, 12, 31, tzinfo=UTC))
    for fact in facts:
        if fact.predicate == "visits" and fact.object in places:
            visits.add(f"visits:{places[fact.object]}")
        elif fact.predicate == "companion_of":
            companions.add(f"companion:{person_names[int(fact.object.split(':')[1])]}")
    true_visits, true_companions = true_facts(gallery)
    result = SeedResult(
        seed,
        fact_score(visits, true_visits),
        fact_score(companions, true_companions),
        len(uncovered_facts(conn)),
        len(facts),
    )
    conn.close()
    return result


def run(seeds: tuple[int, ...] = SEEDS) -> list[SeedResult]:
    return [score_seed(seed) for seed in seeds]


def _fmt(value: float | None) -> str:
    return "n/a (no facts)" if value is None else f"{value:.3f}"


def _git_sha() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() or "unknown"


def format_report(results: list[SeedResult], git_sha: str) -> str:
    lines = [
        "# Phase 06 facts eval (synthetic gallery)",
        "",
        f"- git sha: {git_sha}",
        "- command: `uv run python -m eval.facts_eval --out "
        "docs/eval-reports/06-facts-provenance-deletion.md`",
        f"- seeds: {', '.join(str(r.seed) for r in results)}",
        "- data: injected people and place observations from `eval/generator/gallery.py`; the",
        "  real segmenter and fact step run. No real data, no models.",
        "- truth: `visits` = a POI in 2+ true episodes; `companion_of` = a person in 3+ true",
        "  episodes on 2+ days. Targets: junk rate < 2%, provenance coverage 100% (ADR 0016).",
        "",
        "| Seed | Facts | Visits precision | Visits recall | Companion precision "
        "| Companion recall | Facts without photo evidence |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.seed} | {r.facts} | {_fmt(r.visits.precision)} | {_fmt(r.visits.recall)} "
            f"| {_fmt(r.companions.precision)} | {_fmt(r.companions.recall)} | {r.uncovered} |"
        )
    lines += [
        "",
        "| Other runs | Result |",
        "|---|---|",
        "| Fact precision and junk rate on the owner's real gallery | not measured |",
        "| Hard-forget residues on real data | not measured |",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    text = format_report(run(), _git_sha())
    if args.out is None:
        print(text)  # noqa: T201 - a command-line tool, not src/
    else:
        args.out.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
