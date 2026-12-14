"""Text and image embeddings in one 768-d space (ADR 0007, 0009; architecture.md section 6).

Pure contract: bytes (or text) in, L2-normalised float32 vectors out. No DB, no paths. The real
model sits behind the `Embedder` Protocol; unit tests use `FakeEmbedder`, which never imports
torch. torch and sentence-transformers are an optional extra (`uv sync --extra embed`) and are
imported only when a real model is built.
"""

import hashlib
import io
import os
from importlib import import_module
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from pillow_heif import register_heif_opener

from pixelpal.config import Settings

register_heif_opener()

Vectors = NDArray[np.float32]

# bf16 keeps the fp32 range. fp16 gives silent NaN on this model (ADR 0007), so it is refused.
_TORCH_DTYPES = {
    "bf16": "bfloat16",
    "bfloat16": "bfloat16",
    "fp32": "float32",
    "float32": "float32",
}
_REFUSED_DTYPES = {"fp16", "float16", "half"}
# Model card: queries take a task prefix, images take none (architecture.md section 6).
_QUERY_PREFIX = "task: search result | query: "
_DOCUMENT_PREFIX = "title: none | text: "


class UnsupportedDtypeError(ValueError):
    """The dtype is not safe or not known. Only bf16 and fp32 are allowed."""


class Embedder(Protocol):
    dim: int

    def embed_images(self, images: list[bytes]) -> Vectors: ...

    def embed_text(self, queries: list[str]) -> Vectors: ...

    def embed_documents(self, texts: list[str]) -> Vectors: ...


def resolve_dtype(name: str) -> str:
    """Return the torch dtype name for a config value, or raise."""
    key = name.strip().lower()
    if key in _REFUSED_DTYPES:
        raise UnsupportedDtypeError("fp16 gives silent NaN; use bf16 or fp32")
    if key not in _TORCH_DTYPES:
        raise UnsupportedDtypeError(f"unknown dtype {name!r}; use bf16 or fp32")
    return _TORCH_DTYPES[key]


def normalise_float32(vectors: NDArray[Any]) -> Vectors:
    """Cast to float32 and L2-normalise. bf16 output is only unit length to about 2e-3."""
    out = np.asarray(vectors, dtype=np.float32)
    if not np.isfinite(out).all():
        raise ValueError("embedding has NaN or Inf")
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    if (norms == 0).any():
        raise ValueError("embedding has a zero vector")
    result: Vectors = (out / norms).astype(np.float32)
    return result


def decode_image(data: bytes) -> Image.Image:
    with Image.open(io.BytesIO(data)) as image:
        return image.convert("RGB")


class FakeEmbedder:
    """Deterministic stand-in: a hash of the input seeds a random unit vector. No model."""

    def __init__(self, dim: int = 768) -> None:
        self.dim = dim

    def _vector(self, payload: bytes) -> Vectors:
        seed = int.from_bytes(hashlib.sha256(payload).digest()[:8], "little")
        return np.random.default_rng(seed).normal(size=self.dim).astype(np.float32)

    def embed_images(self, images: list[bytes]) -> Vectors:
        return normalise_float32(np.stack([self._vector(b) for b in images]))

    def embed_text(self, queries: list[str]) -> Vectors:
        return normalise_float32(np.stack([self._vector(q.encode()) for q in queries]))

    def embed_documents(self, texts: list[str]) -> Vectors:
        return normalise_float32(np.stack([self._vector(b"doc:" + t.encode()) for t in texts]))


class SentenceEmbedder:
    """EmbeddingGemma 2 through sentence-transformers. Build one per device, one at a time."""

    def __init__(self, settings: Settings, device: str) -> None:
        # Check the dtype first: a refused dtype must fail before torch is even imported.
        dtype_name = resolve_dtype(settings.embedder_dtype)
        # No network in the MVP (ADR 0015): load the model from the local cache only. Without this
        # the loader asks the Hugging Face hub for the newest version on every start. The variable
        # is read when the libraries are imported, so it is set before them.
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        torch = import_module("torch")
        st = import_module("sentence_transformers")
        self._batch_size = settings.embedder_batch_size
        self._model: Any = st.SentenceTransformer(
            settings.embedder_model_id,
            device=device,
            local_files_only=True,
            model_kwargs={"torch_dtype": getattr(torch, dtype_name)},
            # Audio encoder off: text and image only (spike S2).
            config_kwargs={"audio_config": None},
            processor_kwargs={"max_soft_tokens": settings.embedder_vision_budget},
        )
        self.dim = int(self._model.get_embedding_dimension())

    def embed_images(self, images: list[bytes]) -> Vectors:
        decoded = [decode_image(b) for b in images]
        raw = self._model.encode(decoded, convert_to_numpy=True, batch_size=self._batch_size)
        return normalise_float32(raw)

    def embed_text(self, queries: list[str]) -> Vectors:
        prefixed = [_QUERY_PREFIX + q for q in queries]
        raw = self._model.encode(prefixed, convert_to_numpy=True, batch_size=self._batch_size)
        return normalise_float32(raw)

    def embed_documents(self, texts: list[str]) -> Vectors:
        prefixed = [_DOCUMENT_PREFIX + t for t in texts]
        raw = self._model.encode(prefixed, convert_to_numpy=True, batch_size=self._batch_size)
        return normalise_float32(raw)
