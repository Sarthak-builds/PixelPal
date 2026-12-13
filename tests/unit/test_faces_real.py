"""Real-engine check. Needs the `faces` extra (uv sync --extra faces) and the model files on D:.

The test image is NOT in the repo and no gallery photo is used. Set TEST_FACE_IMAGE to a
public-domain portrait (the scikit-image `astronaut.png`, a NASA photo, works). Run alone; CPU only.
"""

import io
import os
from pathlib import Path

import pytest
from PIL import Image

from pixelpal.config import Settings
from pixelpal.perception.faces import FaceParams, OpenCvFaceEngine, find_faces

pytestmark = pytest.mark.integration


def test_real_engine_returns_unit_vector_and_crop_when_image_has_a_face() -> None:
    path = os.environ.get("TEST_FACE_IMAGE")
    if not path:
        pytest.skip("set TEST_FACE_IMAGE to a public-domain portrait")
    image = Path(path).read_bytes()
    settings = Settings()
    engine = OpenCvFaceEngine(settings)

    detected = engine.detect(image)
    faces = find_faces(engine, engine, image, FaceParams.from_settings(settings))

    assert detected, "YuNet found no face"
    assert engine.embed(image, detected[0]).vector.shape == (128,), "SFace size changed"
    assert len(faces) >= 1
    assert abs(float((faces[0].embedding ** 2).sum()) - 1.0) < 1e-5
    with Image.open(io.BytesIO(faces[0].crop_jpeg)) as crop:
        assert crop.size == (112, 112)
        assert len(crop.getexif()) == 0
