"""BCubed baseline of `assign_faces` on injected synthetic faces (ADR 0016; spec 03, ticket 3.6).

No images and no models: faces come from `eval/generator/faces.py`. Real-face merge rate needs the
owner's labelled faces (spike S3) and stays `not measured`.

Run: uv run python -m eval.faces_eval --out docs/eval-reports/phase-03-faces.md
"""

import argparse
import subprocess
from dataclasses import dataclass
from pathlib import Path

import sqlcipher3
import sqlite_vec

from eval.generator.faces import DEFAULT_NOISE, Face, generate_faces
from eval.metrics.faces import BCubed, bcubed, merge_rate, split_rate
from pixelpal.config import Settings
from pixelpal.db.migrate import migrate
from pixelpal.db.sql import SQL_DIR
from pixelpal.memory.faces_assign import assign_faces

NOW = "2026-01-01T00:00:00Z"
SIBLING_PAIR = ("id00", "id01")


@dataclass(frozen=True)
class FacesResult:
    seed: int
    photos: int
    identities: int
    noise: float
    siblings: float | None  # cosine between the two sibling centres, or None
    faces: int
    assigned: int  # faces with a person after two passes
    persons: int
    bcubed: BCubed  # scored on assigned faces only
    merge_rate: float
    split_rate: float


def _open_memory() -> sqlcipher3.Connection:
    conn = sqlcipher3.connect(":memory:")
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    return conn


def _insert(conn: sqlcipher3.Connection, faces: list[Face]) -> None:
    for f in faces:
        conn.execute(
            "insert or ignore into photos (content_hash, recorded_at) values (?, ?)",
            (f.content_hash, NOW),
        )
        conn.execute(
            "insert into faces (content_hash, face_index, bbox_x, bbox_y, bbox_w, bbox_h,"
            " yunet_score, size_px, quality, clustered, crop_jpeg, recorded_at, model_id)"
            " values (?, ?, 0, 0, 80, 80, 0.9, 80, 0.9, 1, x'00', ?, 'fake')",
            (f.content_hash, f.face_index, NOW),
        )
        conn.execute(
            "insert into vec_face_sface (face_key, clustered, embedding) values (?, 1, ?)",
            (f"{f.content_hash}:{f.face_index}", f.vector.tobytes()),
        )


def run_faces_eval(
    seed: int,
    photos: int,
    identities: int,
    *,
    noise: float = DEFAULT_NOISE,
    siblings: float | None = None,
) -> FacesResult:
    sibling_arg = None if siblings is None else (SIBLING_PAIR, siblings)
    faces = generate_faces(
        seed,
        [f"photo{n:04d}" for n in range(photos)],
        identities,
        noise=noise,
        siblings=sibling_arg,
    )
    conn = _open_memory()
    migrate(conn, SQL_DIR / "schema")
    _insert(conn, faces)
    s = Settings()
    keys = [(f.content_hash, f.face_index) for f in faces]
    for _ in range(2):  # second pass: what `pp consolidate` does for deferred faces
        assign_faces(
            conn,
            keys,
            max_dist=s.faces_max_dist,
            now=NOW,
            min_faces=s.faces_min_faces,
            margin_min=s.faces_margin_min,
            max_exemplars=s.faces_exemplars_max,
        )
    rows = {
        (r[0], r[1]): int(r[2])
        for r in conn.execute("select content_hash, face_index, person_id from face_assignments")
    }
    scored = [f for f in faces if (f.content_hash, f.face_index) in rows]
    truth = [f.identity for f in scored]
    predicted = [rows[(f.content_hash, f.face_index)] for f in scored]
    return FacesResult(
        seed, photos, identities, noise, siblings, len(faces), len(scored), len(set(predicted)),
        bcubed(truth, predicted), merge_rate(truth, predicted), split_rate(truth, predicted),
    )  # fmt: skip


def format_report(rows: list[tuple[str, FacesResult]], git_sha: str) -> str:
    head = rows[0][1]
    lines = [
        "| Setting | Faces | Assigned | Persons | BCubed P | BCubed R | BCubed F1 |"
        " Merge rate | Split rate |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for label, r in rows:
        lines.append(
            f"| {label} | {r.faces} | {r.assigned} | {r.persons} | {r.bcubed.precision:.3f} |"
            f" {r.bcubed.recall:.3f} | {r.bcubed.f1:.3f} | {r.merge_rate:.3f} |"
            f" {r.split_rate:.3f} |"
        )
    table = "\n".join(lines)
    return f"""# Phase 03 face clustering baseline (synthetic faces)

- git sha: {git_sha}
- seed: {head.seed}, photos: {head.photos}, identities: {head.identities}
- data: injected unit vectors (`eval/generator/faces.py`), 128 dimensions. No images, no models.
- method: `assign_faces` twice on an in-memory migrated DB, Settings defaults. BCubed, merge rate
  and split rate are scored on assigned faces only (`eval/metrics/faces.py`).
- `siblings` rows: the centres of `id00` and `id01` have the stated cosine.

{table}

| Measure | Value |
|---|---|
| Merge rate, real faces (SFace on the owner's labelled faces) | not measured |
"""


def _git_sha() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() or "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photos", type=int, default=300)
    parser.add_argument("--identities", type=int, default=10)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=Path("docs/eval-reports/phase-03-faces.md"))
    a = parser.parse_args()
    rows = [
        ("default noise", run_faces_eval(a.seed, a.photos, a.identities)),
        (
            "siblings, centre cosine 0.8",
            run_faces_eval(a.seed, a.photos, a.identities, siblings=0.8),
        ),
        (
            "siblings, centre cosine 0.95",
            run_faces_eval(a.seed, a.photos, a.identities, siblings=0.95),
        ),
    ]
    a.out.write_text(format_report(rows, _git_sha()), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
