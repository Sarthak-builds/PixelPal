"""Settings: the one place for paths and defaults. Read from PP_* environment variables."""

import os
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_db_path() -> Path:
    # Read at call time, not import time, so tests can point it at a temp folder.
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "PixelPal" / "pixelpal.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PP_", extra="ignore")

    db_path: Path = Field(default_factory=_default_db_path)
    home_tz: str = "Asia/Kolkata"
    # PP_SOURCE_FOLDERS is a JSON list of folder paths.
    source_folders: list[Path] = Field(default_factory=list)

    # Embedder (ADR 0007, 0009). Values follow spike S2: bf16, vision budget 280, batch <= 8 on
    # the 4 GB GPU. Change them with PP_EMBEDDER_* variables; never edit code.
    embedder_model_id: str = "google/embeddinggemma-2"
    embedder_device: str = "cuda"  # images
    embedder_text_device: str = "cpu"  # query text (about 75 ms on CPU, spike S2)
    embedder_dtype: str = "bf16"  # "bf16" or "fp32"; fp16 is refused (silent NaN)
    embedder_vision_budget: int = 280
    embedder_batch_size: int = 8

    # Search (ADR 0014; architecture.md section 8). RRF weights are in the order
    # (fts, img, txt); PP_SEARCH_RRF_WEIGHTS is a JSON list. Equal weights until an eval says else.
    search_rrf_weights: list[float] = Field(default_factory=lambda: [1.0, 1.0, 1.0])

    @field_validator("search_rrf_weights")
    @classmethod
    def _three_rrf_weights(cls, weights: list[float]) -> list[float]:
        # One weight per retriever (fts, img, txt); a wrong count must fail at load, not mid-query.
        if len(weights) != 3:
            raise ValueError("search_rrf_weights needs three values (fts, img, txt)")
        return weights

    search_depth: int = 100  # items each retriever returns
    search_limit: int = 20  # items the fused list returns
    # At or below this many candidates, score vectors exactly with numpy instead of the vec0 index.
    search_exact_threshold: int = 2000

    # OCR (ADR 0007, 0009). The gate runs one text-box detector pass; recognition runs only when it
    # finds at least `ocr_min_boxes` boxes. The Devanagari recogniser is a model file chosen by the
    # owner (PP_OCR_DEVANAGARI_REC_MODEL); empty means the default English recogniser only.
    ocr_min_boxes: int = 3  # start value
    ocr_languages: str = "en,hi"
    ocr_devanagari_rec_model: str = ""
