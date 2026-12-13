"""Real-model checks. Need the `embed` extra, a GPU, and the cached model. Run alone."""

import io

import numpy as np
import pytest
from PIL import Image

from pixelpal.config import Settings

pytestmark = pytest.mark.integration


def solid(colour: tuple[int, int, int]) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (256, 256), colour).save(out, "PNG")
    return out.getvalue()


def test_real_vectors_are_unit_norm_and_near_caption_when_encoded() -> None:
    from pixelpal.perception.embedder import SentenceEmbedder

    settings = Settings()
    images = SentenceEmbedder(settings, device=settings.embedder_device)
    vectors = images.embed_images([solid((255, 0, 0)), solid((0, 0, 255))])
    del images  # one model at a time: free the GPU before the CPU text model loads
    text = SentenceEmbedder(settings, device=settings.embedder_text_device)
    queries = text.embed_text(["a solid red image", "a solid blue image"])

    assert vectors.shape == (2, 768)
    assert np.isfinite(vectors).all()
    assert np.abs(np.linalg.norm(vectors, axis=1) - 1.0).max() < 1e-3
    assert np.abs(np.linalg.norm(queries, axis=1) - 1.0).max() < 1e-3
    assert vectors[0] @ queries[0] > vectors[0] @ queries[1]
