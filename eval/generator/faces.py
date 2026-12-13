"""Injected face observations for the synthetic gallery (ADR 0016, spec 03, ticket 3.6).

No images and no models. Each identity is a centre on the unit sphere; each face is the
centre plus gaussian noise, unit-normalised, float32. The same seed always gives the same
faces. This module only adds data: the v0 timeline and its ground truth stay as they are.
"""

import json
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

DEFAULT_DIM = 128
DEFAULT_NOISE = 0.3  # total noise norm before normalising; about 0.92 cosine to the centre
MAX_FACES_PER_PHOTO = 3

Siblings = tuple[tuple[str, str], float]  # ((identity, identity), cosine between their centres)


@dataclass(frozen=True)
class Face:
    content_hash: str
    face_index: int  # position of the face inside its photo
    identity: str  # the truth
    vector: NDArray[np.float32]


def _unit(vector: NDArray[np.float64]) -> NDArray[np.float64]:
    return vector / np.linalg.norm(vector)


def _centres(
    rng: np.random.Generator, names: list[str], dim: int, siblings: Siblings | None
) -> dict[str, NDArray[np.float64]]:
    centres = {name: _unit(rng.standard_normal(dim)) for name in names}
    if siblings is not None:
        (first, second), cosine = siblings
        if first not in centres or second not in centres or first == second:
            raise ValueError("siblings must name two different known identities")
        if not -1.0 < cosine < 1.0:
            raise ValueError("sibling cosine must be inside (-1, 1)")
        base = centres[first]
        other = rng.standard_normal(dim)
        other = _unit(other - (other @ base) * base)  # orthogonal to the base centre
        centres[second] = cosine * base + np.sqrt(1.0 - cosine**2) * other
    return centres


def generate_faces(
    seed: int,
    photo_hashes: list[str],
    identities: int,
    *,
    dim: int = DEFAULT_DIM,
    noise: float = DEFAULT_NOISE,
    siblings: Siblings | None = None,
) -> list[Face]:
    if identities < 1:
        raise ValueError("need at least one identity")
    rng = np.random.default_rng(seed)  # local generator: no global state
    pick = random.Random(seed)
    names = [f"id{n:02d}" for n in range(identities)]
    centres = _centres(rng, names, dim, siblings)
    faces: list[Face] = []
    for content_hash in photo_hashes:
        count = pick.randint(1, MAX_FACES_PER_PHOTO)
        chosen = pick.sample(names, min(count, len(names)))  # one identity once per photo
        for face_index, who in enumerate(chosen):
            vector = _unit(centres[who] + noise * rng.standard_normal(dim) / np.sqrt(dim))
            faces.append(Face(content_hash, face_index, who, vector.astype(np.float32)))
    return faces


def write_face_ground_truth(faces: list[Face], path: Path) -> None:
    lines = [
        json.dumps(
            {"content_hash": f.content_hash, "face_index": f.face_index, "identity": f.identity}
        )
        for f in faces
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
