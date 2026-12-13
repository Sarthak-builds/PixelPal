import json
from pathlib import Path

import numpy as np
from eval.generator.faces import generate_faces, write_face_ground_truth
from eval.generator.generate import generate, write_ground_truth


def test_face_generator_is_deterministic_when_seed_fixed() -> None:
    a = generate_faces(seed=5, photo_hashes=["h1", "h2", "h3"], identities=4)
    b = generate_faces(seed=5, photo_hashes=["h1", "h2", "h3"], identities=4)
    c = generate_faces(seed=6, photo_hashes=["h1", "h2", "h3"], identities=4)

    assert [(f.identity, f.content_hash, f.face_index) for f in a] == [
        (f.identity, f.content_hash, f.face_index) for f in b
    ]
    assert all(np.array_equal(x.vector, y.vector) for x, y in zip(a, b, strict=True))
    assert not all(np.array_equal(x.vector, y.vector) for x, y in zip(a, c, strict=True))


def test_face_vectors_are_unit_float32_with_requested_dimension() -> None:
    faces = generate_faces(seed=1, photo_hashes=[f"h{i}" for i in range(20)], identities=5, dim=64)

    assert faces
    for face in faces:
        assert face.vector.dtype == np.float32
        assert face.vector.shape == (64,)
        assert abs(float(np.linalg.norm(face.vector)) - 1.0) < 1e-5


def test_default_dimension_is_128() -> None:
    faces = generate_faces(seed=1, photo_hashes=["h"], identities=2)

    assert faces[0].vector.shape == (128,)


def test_face_indexes_are_unique_per_photo() -> None:
    faces = generate_faces(seed=2, photo_hashes=[f"h{i}" for i in range(30)], identities=5)

    keys = [(f.content_hash, f.face_index) for f in faces]
    assert len(keys) == len(set(keys))


def test_same_identity_is_closer_than_different_identity() -> None:
    faces = generate_faces(seed=3, photo_hashes=[f"h{i}" for i in range(60)], identities=4)
    by_id: dict[str, list[np.ndarray]] = {}
    for f in faces:
        by_id.setdefault(f.identity, []).append(f.vector)
    ids = sorted(by_id)

    same = float(by_id[ids[0]][0] @ by_id[ids[0]][1])
    other = float(by_id[ids[0]][0] @ by_id[ids[1]][0])

    assert same > other


def test_sibling_centres_have_requested_cosine() -> None:
    faces = generate_faces(
        seed=4,
        photo_hashes=[f"h{i}" for i in range(400)],
        identities=4,
        noise=0.01,
        siblings=(("id00", "id01"), 0.9),
    )
    mean = {}
    for ident in ("id00", "id01", "id02"):
        vecs = np.stack([f.vector for f in faces if f.identity == ident])
        centre = vecs.mean(axis=0)
        mean[ident] = centre / np.linalg.norm(centre)

    assert abs(float(mean["id00"] @ mean["id01"]) - 0.9) < 0.02
    assert float(mean["id00"] @ mean["id02"]) < 0.5


def test_face_ground_truth_adds_rows_and_leaves_v0_file_unchanged(tmp_path: Path) -> None:
    photos = generate(seed=7, count=20)
    v0 = tmp_path / "ground_truth.jsonl"
    write_ground_truth(photos, v0)
    before = v0.read_bytes()
    faces = generate_faces(seed=7, photo_hashes=[p.content_hash for p in photos], identities=3)
    path = tmp_path / "face_ground_truth.jsonl"

    write_face_ground_truth(faces, path)

    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == len(faces)
    assert set(rows[0]) == {"content_hash", "face_index", "identity"}
    assert v0.read_bytes() == before
