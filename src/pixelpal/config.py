"""Settings: the one place for paths and defaults. Read from PP_* environment variables."""

import os
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

from pixelpal.setup.config_file import default_config_path


def _default_db_path() -> Path:
    # Read at call time, not import time, so tests can point it at a temp folder.
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "PixelPal" / "pixelpal.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PP_", extra="ignore")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Order: arguments, environment, the wizard's config.toml, then defaults (spec 12)."""
        toml = TomlConfigSettingsSource(settings_cls, toml_file=default_config_path())
        return (init_settings, env_settings, toml, file_secret_settings)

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

    # Intent classifier (ticket 7.5; ADR 0014). Start values until the calibration set is measured.
    intent_min_score: float = 0.55
    intent_min_margin: float = 0.05

    # OCR (ADR 0007, 0009). The gate runs one text-box detector pass; recognition runs only when it
    # finds at least `ocr_min_boxes` boxes. The Devanagari recogniser is a model file chosen by the
    # owner (PP_OCR_DEVANAGARI_REC_MODEL); empty means the default English recogniser only.
    ocr_min_boxes: int = 3  # start value
    ocr_languages: str = "en,hi"
    ocr_devanagari_rec_model: str = ""

    # Faces (ADR 0009, 0011; architecture.md section 6). Model files live outside the repo; the
    # sha256 of each file is checked before it loads. Every number is a start value, calibrated on
    # the owner's labelled faces (spike S3). Quality = detector score * min(1, size / full_px).
    faces_yunet_path: Path = Path(
        "D:/pixelpal-cache/hf/hub/models--opencv--face_detection_yunet/snapshots/"
        "3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/face_detection_yunet_2023mar.onnx"
    )
    faces_yunet_sha256: str = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
    faces_sface_path: Path = Path(
        "D:/pixelpal-cache/hf/hub/models--opencv--face_recognition_sface/snapshots/"
        "3d7082438a6e4551e840c9b2bb60b71e8da4b524/face_recognition_sface_2021dec.onnx"
    )
    faces_sface_sha256: str = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"
    faces_score_min: float = 0.7  # YuNet score
    faces_min_px: int = 40  # smaller faces are stored but not clustered
    faces_quality_full_px: int = 80  # at this size or more, size adds no penalty
    faces_quality_min: float = 0.5  # the assigner (task 3.2) clusters only at or above this

    # Face assignment (ADR 0011; spec 03 grill). 0.363 is the OpenCV SFace reference: two faces
    # match at cosine similarity >= 0.363. vec0 reports cosine distance = 1 - similarity, so the
    # distance form is `faces_max_dist`. All values are start values.
    faces_match_cosine_min: float = 0.363
    faces_min_faces: int = 3  # core point size, and faces a person needs to become visible
    faces_margin_min: float = 0.05  # below this best-minus-second score the item goes to review
    faces_exemplars_max: int = 20
    # Two persons are proposed for a merge when their exemplars reach this cosine similarity.
    # Stricter than the match threshold: a start value, tuned on the owner's check (spike S3).
    faces_merge_cosine_min: float = 0.5

    @property
    def faces_max_dist(self) -> float:
        return 1.0 - self.faces_match_cosine_min

    # Document detection (ADR 0017; spec 04). All values are start values, not measured. A type
    # scores: number (strong = Aadhaar with checksum, PAN; weak = passport or licence pattern)
    # + keywords (first hit, then each extra hit, up to a cap) + image (cosine to the prototype
    # text, only on top of other evidence). At `docs_conf_min` or more the photo gets that type;
    # at `docs_other_min` or more it is `other`; below that it is not a document.
    docs_prototype_prompt: str = "a photo of an identity card"
    docs_image_sim_min: float = 0.25
    docs_conf_min: float = 0.6
    docs_other_min: float = 0.4
    docs_w_number_strong: float = 0.6
    docs_w_number_weak: float = 0.3
    docs_w_keyword_first: float = 0.3
    docs_w_keyword_extra: float = 0.1
    docs_w_keyword_max: float = 0.4
    docs_w_image: float = 0.2
    # A photo with a document detection is sensitive: its 256 px thumbnail is blurred with this
    # Gaussian radius (pixels). Start value, not measured.
    thumb_blur_radius: float = 12.0

    # PIN (ADR 0015). All numbers are start values. After `pin_max_tries` wrong tries the PIN is
    # locked for `pin_lock_minutes`; each next lock lasts `pin_lock_growth` times longer.
    pin_min_length: int = 6
    pin_max_tries: int = 5
    pin_lock_minutes: int = 15
    pin_lock_growth: float = 2.0
    pin_scrypt_n: int = 2**14
    pin_scrypt_r: int = 8
    pin_scrypt_p: int = 1

    # Places (ADR 0018; spec 05). Reference lookup radii and list size, all start values.
    # `places_reference_path` is the read-only file built by scripts/build_reference.py (ADR 0006).
    places_reference_path: Path | None = None
    places_poi_radius_m: float = 100.0
    places_top_k: int = 3
    places_locality_radius_m: float = 5000.0
    # Scoring start values (ADR 0018): distance scale, minimum score, minimum lead.
    places_scale_m: float = 40.0
    places_min_score: float = 0.3
    places_min_lead: float = 0.1

    # Episode segmenter start values (ADR 0011; architecture.md section 7.2). Measured later.
    episode_gap_ratio: float = 17.0
    episode_gap_window: int = 10
    episode_min_split_minutes: float = 5.0
    episode_max_gap_hours: float = 6.0
    episode_gps_jump_m: float = 1500.0
    episode_merge_max_gap_hours: float = 2.0
    episode_merge_radius_m: float = 200.0

    # Relations the owner may state about a person (ADR 0013; spec 06, ticket 6.6).
    state_relations: list[str] = Field(
        default_factory=lambda: [
            "mother",
            "father",
            "sibling",
            "partner",
            "child",
            "friend",
            "relative",
            "colleague",
        ]
    )

    # Trip grouping start values (ADR 0018; architecture.md section 7.2 step 6). Measured later.
    trip_min_distance_km: float = 75.0
    trip_max_gap_days: float = 2.0
    trip_min_episodes: int = 2
    trip_min_span_days: float = 1.0

    # Web UI and launcher (ADR 0015, ADR 0021; spec 08). All start values.
    serve_host: Literal["127.0.0.1"] = "127.0.0.1"  # loopback only (CLAUDE.md section 10)
    serve_port: int = 8000
    page_size: int = 24
    reveal_minutes: int = 5
    forget_confirm_word: str = "forget"
    # `Ctrl+Alt+Space` is taken on the owner's machine, so the default differs.
    launcher_hotkey: str = "ctrl+shift+space"
