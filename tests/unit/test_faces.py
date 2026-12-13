import io

import numpy as np
import pytest
from PIL import Image

from pixelpal.config import Settings
from pixelpal.perception.faces import (
    DetectedFace,
    FaceParams,
    FakeFaceEngine,
    face_quality,
    find_faces,
)

IMAGE = b"image-with-faces"
LANDMARKS = ((0.0, 0.0),) * 5
PARAMS = FaceParams(score_min=0.7, min_px=40, quality_full_px=80)


def detected(size: int, score: float = 0.9) -> DetectedFace:
    return DetectedFace(10.0, 10.0, float(size), float(size), score, LANDMARKS)


def test_small_face_stored_but_marked_unclustered() -> None:
    engine = FakeFaceEngine({IMAGE: [detected(30), detected(120)]})

    faces = find_faces(engine, engine, IMAGE, PARAMS)

    assert [(f.face_index, f.size, f.clustered) for f in faces] == [(0, 30, False), (1, 120, True)]


def test_embedding_is_unit_norm() -> None:
    engine = FakeFaceEngine({IMAGE: [detected(100)]})

    (face,) = find_faces(engine, engine, IMAGE, PARAMS)

    assert face.embedding.dtype == np.float32
    assert float(np.linalg.norm(face.embedding)) == pytest.approx(1.0, abs=1e-5)


def test_quality_uses_detector_score_and_size() -> None:
    assert face_quality(score=0.9, size=80, params=PARAMS) == pytest.approx(0.9)
    assert face_quality(score=0.9, size=200, params=PARAMS) == pytest.approx(0.9)
    assert face_quality(score=0.9, size=40, params=PARAMS) == pytest.approx(0.45)
    assert face_quality(score=0.6, size=80, params=PARAMS) == pytest.approx(0.6)


def test_face_dropped_when_detector_score_is_below_threshold() -> None:
    engine = FakeFaceEngine({IMAGE: [detected(100, score=0.5), detected(100, score=0.8)]})

    faces = find_faces(engine, engine, IMAGE, PARAMS)

    assert [f.score for f in faces] == [pytest.approx(0.8)]


def test_crop_is_a_112_px_jpeg_without_exif() -> None:
    engine = FakeFaceEngine({IMAGE: [detected(100)]})

    (face,) = find_faces(engine, engine, IMAGE, PARAMS)

    with Image.open(io.BytesIO(face.crop_jpeg)) as crop:
        assert crop.format == "JPEG"
        assert crop.size == (112, 112)
        assert len(crop.getexif()) == 0


def test_params_follow_settings_when_built_from_them() -> None:
    params = FaceParams.from_settings(Settings())

    assert (params.score_min, params.min_px, params.quality_full_px) == (0.7, 40, 80)
