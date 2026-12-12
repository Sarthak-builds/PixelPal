"""Spike S2: EmbeddingGemma 2 throughput and dtype safety. Throwaway; never imported by src/."""
import numpy as np
import torch
from PIL import Image
from sentence_transformers import SentenceTransformer

MODEL_ID = "google/embeddinggemma-2"  # spike only; product code reads it from config


def load_embedder(
    dtype: torch.dtype, device: str, max_soft_tokens: int = 280
) -> SentenceTransformer:
    # Audio encoder off: PixelPal needs text and image only (model card: 440M).
    # max_soft_tokens is the vision budget (card: 70 to 1120); found in the
    # processor config and shown to reach the image processor by probe.
    return SentenceTransformer(
        MODEL_ID,
        device=device,
        model_kwargs={"torch_dtype": dtype},
        config_kwargs={"audio_config": None},
        processor_kwargs={"max_soft_tokens": max_soft_tokens},
    )


def embed_images(
    model: SentenceTransformer, images: list[Image.Image], batch_size: int = 32
) -> np.ndarray:
    vectors = model.encode(images, convert_to_numpy=True, batch_size=batch_size).astype(
        np.float32
    )
    # bf16 output is only unit length to about 2e-3, so renormalise in float32.
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def synthetic_images(count: int, seed: int, size: int = 256) -> list[Image.Image]:
    """Random colour blocks. Fake data only; no real photos in spikes."""
    rng = np.random.default_rng(seed)
    images = []
    for _ in range(count):
        blocks = rng.integers(0, 256, size=(4, 4, 3), dtype=np.uint8)
        pixels = np.kron(blocks, np.ones((size // 4, size // 4, 1), dtype=np.uint8))
        images.append(Image.fromarray(pixels, mode="RGB"))
    return images
