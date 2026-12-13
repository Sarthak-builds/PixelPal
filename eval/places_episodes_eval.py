"""Boundary F1 and place top-1 on the synthetic gallery (ADR 0016, ADR 0018; spec 05).

No files, no images, no models. The gallery plan is the truth; the segmenter and `choose_place`
are the code under test. Real-gallery numbers and real cafe coverage stay `not measured`.

Run: uv run python -m eval.places_episodes_eval --out docs/eval-reports/05-places-episodes.md
"""

import argparse
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import sqlcipher3
import sqlite_vec

from eval.generator.gallery import Gallery, generate_gallery
from eval.metrics.episodes import BoundaryScore, boundary_f1, place_top1
from pixelpal.config import Settings
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.consolidate import ConsolidateParams, consolidate_connection
from pixelpal.memory.episodes import SegmenterConfig, SegmentPhoto, segment
from pixelpal.memory.faces_assign import AssignParams
from pixelpal.memory.places_fuse import PlaceScoringConfig, ScoredInput, choose_place
from pixelpal.perception.geo import GeoPoint
from pixelpal.perception.places import ReferenceData, lookup_places
from pixelpal.reference_records import PoiRecord

SEEDS = (1, 2, 3)
NOW = "2026-01-01T00:00:00Z"
_ASSIGN = AssignParams(max_dist=0.637, min_faces=3, margin_min=0.05, max_exemplars=20)


@dataclass(frozen=True)
class SeedResult:
    seed: int
    segmenter: BoundaryScore
    database: BoundaryScore
    place_top1: float
    geotagged: int


def segmenter_score(gallery: Gallery) -> BoundaryScore:
    photos = [
        SegmentPhoto(
            content_hash=p.content_id,
            taken_at_utc=p.taken_at_utc,
            lat=p.lat,
            lon=p.lon,
            camera=p.camera,
            time_source=p.time_source,
        )
        for p in gallery.photos
    ]
    drafts = segment(photos, SegmenterConfig())
    return boundary_f1(gallery.boundaries, [d.start for d in drafts[1:]])


def database_score(gallery: Gallery) -> BoundaryScore:
    """The same gallery through `photos` rows and the whole consolidate pass."""
    conn = sqlcipher3.connect(":memory:")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    migrate(conn, SQL_DIR / "schema")
    for p in gallery.photos:
        conn.execute(
            "insert into photos (content_hash, taken_at_utc, time_source, camera_make,"
            " gps_lat, gps_lon, recorded_at) values (?, ?, ?, ?, ?, ?, ?)",
            (
                p.content_id,
                p.taken_at_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                p.time_source,
                "Acme" if p.camera else None,
                p.lat,
                p.lon,
                NOW,
            ),
        )
    consolidate_connection(conn, ConsolidateParams(assign=_ASSIGN, merge_dist=0.5), NOW)
    starts = [
        datetime.fromisoformat(r[0])
        for r in conn.execute("select start_utc from episodes order by start_utc").fetchall()
    ]
    conn.close()
    return boundary_f1(gallery.boundaries, starts[1:])


def place_top1_score(gallery: Gallery) -> tuple[float, int]:
    """Look up each geotagged photo in a fake POI set built from the plan, then `choose_place`."""
    pois = [
        PoiRecord(id=i, source_id=name, name=name, category="cafe", lat=lat, lon=lon)
        for i, (name, (lat, lon)) in enumerate(sorted(gallery.poi_points.items()), start=1)
    ]
    reference = ReferenceData.from_records(pois, [])
    settings, config = Settings(), PlaceScoringConfig()
    by_id = {p.content_id: p for p in gallery.photos}
    predicted: dict[str, str | None] = {}
    for content_id in gallery.poi_truth:
        photo = by_id[content_id]
        assert photo.lat is not None and photo.lon is not None
        found = lookup_places(GeoPoint(lat=photo.lat, lon=photo.lon), reference, settings=settings)
        scored = [
            ScoredInput(poi_id=c.poi_id, name=c.name, category=c.category, distance_m=c.distance_m)
            for c in found
        ]
        choice = choose_place(scored, config)
        keys = {c.poi_id: c.source_id for c in found}
        predicted[content_id] = (
            keys[choice.poi_id] if choice is not None and choice.poi_id is not None else None
        )
    return place_top1(gallery.poi_truth, predicted), len(gallery.poi_truth)


def run(seeds: tuple[int, ...] = SEEDS) -> list[SeedResult]:
    results = []
    for seed in seeds:
        gallery = generate_gallery(seed)
        top1, geotagged = place_top1_score(gallery)
        results.append(
            SeedResult(seed, segmenter_score(gallery), database_score(gallery), top1, geotagged)
        )
    return results


def _git_sha() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() or "unknown"


def format_report(results: list[SeedResult], git_sha: str) -> str:
    lines = [
        "# Phase 05 places and episodes eval (synthetic gallery)",
        "",
        f"- git sha: {git_sha}",
        "- command: `uv run python -m eval.places_episodes_eval --out "
        "docs/eval-reports/05-places-episodes.md`",
        f"- seeds: {', '.join(str(r.seed) for r in results)}",
        "- data: injected observations from `eval/generator/gallery.py` (fake points in open sea,",
        "  fake POIs placed from the plan). No real data, no models.",
        "- Boundary F1 tolerance: ±15 min. Target: 0.85 (ADR 0016).",
        "",
        "| Seed | Path | Precision | Recall | F1 |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        for name, s in (("segmenter", r.segmenter), ("database", r.database)):
            lines.append(f"| {r.seed} | {name} | {s.precision:.3f} | {s.recall:.3f} | {s.f1:.3f} |")
    lines += ["", "| Seed | Geotagged photos | Place top-1 |", "|---|---|---|"]
    lines += [f"| {r.seed} | {r.geotagged} | {r.place_top1:.3f} |" for r in results]
    lines += [
        "",
        "- `segmenter`: `segment()` on the photos. `database`: `photos` rows through the whole",
        "  `consolidate` pass. The gallery photos carry no place keys, so the place merge rule",
        "  is not part of these numbers.",
        "- Place top-1: `lookup_places` then `choose_place`, against the fake POI of the plan.",
        "  Photos lie within about 21 m of their POI and the nearest other POI is 300 m away, so",
        "  this checks the code path, not real-world coverage.",
        "",
        "| Other runs | Result |",
        "|---|---|",
        "| Boundary F1 on the owner's real gallery | not measured |",
        "| Place top-1 on real photos | not measured |",
        "| Real cafe coverage of the reference file | not measured |",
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
