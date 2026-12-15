import io
import os
import sys

import numpy as np
import pytest
from PIL import Image

from pixelpal.config import Settings
from pixelpal.perception.embedder import (
    FakeEmbedder,
    SentenceEmbedder,
    UnsupportedDtypeError,
    normalise_float32,
)


def png_bytes(colour: tuple[int, int, int]) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (16, 16), colour).save(out, "PNG")
    return out.getvalue()


def assert_unit_norm(vectors: np.ndarray) -> None:
    assert vectors.dtype == np.float32
    assert np.isfinite(vectors).all()
    assert np.abs(np.linalg.norm(vectors, axis=1) - 1.0).max() < 1e-3


def test_vectors_are_unit_norm_when_encoded() -> None:
    embedder = FakeEmbedder(dim=768)

    images = embedder.embed_images([png_bytes((i, 0, 0)) for i in range(10)])
    queries = embedder.embed_text(["red car", "beach"])

    assert images.shape == (10, 768)
    assert queries.shape == (2, 768)
    assert_unit_norm(images)
    assert_unit_norm(queries)


def test_fake_embedder_is_deterministic_when_same_input() -> None:
    data = png_bytes((1, 2, 3))

    first = FakeEmbedder().embed_images([data])
    second = FakeEmbedder().embed_images([data])

    assert np.array_equal(first, second)


def test_normalise_restores_unit_norm_when_bf16_noise() -> None:
    # bf16 output is only unit length to about 2e-3 (spike S2), so we renormalise in float32.
    rng = np.random.default_rng(0)
    raw = rng.normal(size=(50, 768)).astype(np.float32)
    raw = raw / np.linalg.norm(raw, axis=1, keepdims=True) * 1.002

    assert_unit_norm(normalise_float32(raw))


def test_normalise_fails_when_vector_has_nan() -> None:
    raw = np.ones((2, 4), dtype=np.float32)
    raw[1, 2] = np.nan

    with pytest.raises(ValueError, match="NaN"):
        normalise_float32(raw)


@pytest.mark.parametrize("name", ["fp16", "float16", "half", "FP16"])
def test_embedder_refuses_fp16(name: str) -> None:
    settings = Settings(embedder_dtype=name)

    with pytest.raises(UnsupportedDtypeError):
        SentenceEmbedder(settings, device="cpu")


def test_embedder_import_does_not_load_torch_when_unit_tests_run() -> None:
    assert "torch" not in sys.modules


def test_model_loads_from_local_files_only_when_embedder_is_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No network in the MVP: the loader must never ask the model hub for a newer version."""
    import types

    from pixelpal.config import Settings
    from pixelpal.perception import embedder as embedder_module

    seen: dict[str, object] = {}

    class FakeModel:
        def get_embedding_dimension(self) -> int:
            return 8

    class FakeSentenceTransformer(FakeModel):
        def __init__(self, model_id: str, **kwargs: object) -> None:
            seen.update(kwargs)

    fake_torch = types.SimpleNamespace(bfloat16="bf16", float32="fp32")
    fake_st = types.SimpleNamespace(SentenceTransformer=FakeSentenceTransformer)
    modules = {"torch": fake_torch, "sentence_transformers": fake_st}
    monkeypatch.setattr(embedder_module, "import_module", lambda name: modules[name])
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)

    embedder_module.SentenceEmbedder(Settings(), "cpu")

    assert seen["local_files_only"] is True
    assert os.environ["HF_HUB_OFFLINE"] == "1"
