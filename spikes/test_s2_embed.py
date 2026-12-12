import numpy as np
import pytest
import torch
from s2_embed import embed_images, load_embedder, synthetic_images
from sentence_transformers import SentenceTransformer

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def bf16_model() -> SentenceTransformer:
    return load_embedder(torch.bfloat16, "cuda")


def test_embeddings_have_no_nan_when_bf16(bf16_model: SentenceTransformer) -> None:
    vectors = embed_images(bf16_model, synthetic_images(8, seed=1))

    assert vectors.shape == (8, 768)
    assert not np.isnan(vectors).any()


def test_vectors_are_unit_norm_when_normalised(bf16_model: SentenceTransformer) -> None:
    vectors = embed_images(bf16_model, synthetic_images(8, seed=2)).astype(np.float32)

    norms = np.linalg.norm(vectors, axis=1)

    # Spec: every norm is 1 within 1e-3 (a known-good literal, not recomputed).
    assert np.all(np.abs(norms - 1.0) < 1e-3)
