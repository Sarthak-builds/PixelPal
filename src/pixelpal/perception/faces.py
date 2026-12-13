"""Find and embed faces (ADR 0009, 0011; architecture.md section 6).

Pure contract: image bytes in, faces out. No DB, no paths. The real engine (OpenCV YuNet to find
faces, SFace to embed them) sits behind the `FaceDetector` and `FaceEmbedder` Protocols. Unit tests
use `FakeFaceEngine`, which imports no OpenCV. opencv-python-headless is an optional extra
(`uv sync --extra faces`), imported only when the real engine is built.

A face crop is personal data. This module never logs a crop, a vector, or a path. The crop is a
112 px JPEG made from pixels only, so it holds no EXIF.
"""

import hashlib
import io
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, Protocol, Self

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from pixelpal.config import Settings

register_heif_opener()

Vector = NDArray[np.float32]

CROP_SIZE = 112  # SFace input size; the stored crop has the same size
DETECT_MAX_SIDE = 1280  # big photos are shrunk for detection only (speed)
LANDMARK_COUNT = 5  # YuNet: two eyes, nose, two mouth corners
# The unit tests use a small vector; SFace's real size is checked by the integration test.
FAKE_DIM = 128


@dataclass(frozen=True)
class DetectedFace:
    """One face found by the detector. All values are pixels of the original photo."""

    x: float
    y: float
    w: float
    h: float
    score: float  # YuNet confidence
    landmarks: tuple[tuple[float, float], ...]  # 5 points: right eye, left eye, nose, mouth


@dataclass(frozen=True)
class RawEmbedding:
    vector: Vector  # not yet normalised
    crop_jpeg: bytes  # aligned 112 x 112, no EXIF


class FaceDetector(Protocol):
    def detect(self, image_bytes: bytes) -> list[DetectedFace]: ...


class FaceEmbedder(Protocol):
    def embed(self, image_bytes: bytes, face: DetectedFace) -> RawEmbedding: ...


class FaceEngine(FaceDetector, FaceEmbedder, Protocol):
    """Both halves in one object: what `pp index` builds, once, when `faces` jobs exist."""


@dataclass(frozen=True)
class FaceParams:
    """Start values from config (ADR 0009, 0011)."""

    score_min: float
    min_px: int
    quality_full_px: int

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        return cls(
            score_min=settings.faces_score_min,
            min_px=settings.faces_min_px,
            quality_full_px=settings.faces_quality_full_px,
        )


@dataclass(frozen=True)
class FoundFace:
    face_index: int  # position among the faces of this photo, after the score filter
    x: int
    y: int
    w: int
    h: int
    score: float
    size: int  # the shorter side of the box, in pixels of the original photo
    quality: float
    clustered: bool  # False: a small face, kept as an observation but never clustered
    embedding: Vector  # float32, L2-normalised
    crop_jpeg: bytes


def face_quality(*, score: float, size: int, params: FaceParams) -> float:
    """Quality from the detector score and the face size only (ADR 0011). No blur model."""
    return score * min(1.0, size / params.quality_full_px)


def find_faces(
    detector: FaceDetector, embedder: FaceEmbedder, image_bytes: bytes, params: FaceParams
) -> list[FoundFace]:
    found: list[FoundFace] = []
    for face in detector.detect(image_bytes):
        if face.score < params.score_min:
            continue
        raw = embedder.embed(image_bytes, face)
        size = int(min(face.w, face.h))
        found.append(
            FoundFace(
                face_index=len(found),
                x=round(face.x),
                y=round(face.y),
                w=round(face.w),
                h=round(face.h),
                score=face.score,
                size=size,
                quality=face_quality(score=face.score, size=size, params=params),
                clustered=size >= params.min_px,
                embedding=_unit(raw.vector),
                crop_jpeg=raw.crop_jpeg,
            )
        )
    return found


def _unit(vector: Vector) -> Vector:
    flat = np.asarray(vector, dtype=np.float32).reshape(-1)
    return (flat / np.linalg.norm(flat)).astype(np.float32)


def _jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)  # no exif= argument: nothing is copied over
    return out.getvalue()


class FakeFaceEngine:
    """Deterministic stand-in. `faces_by_image` maps image bytes to the faces it "contains"."""

    dim = FAKE_DIM

    def __init__(self, faces_by_image: dict[bytes, list[DetectedFace]]) -> None:
        self._faces = faces_by_image

    def detect(self, image_bytes: bytes) -> list[DetectedFace]:
        return list(self._faces.get(image_bytes, []))

    def embed(self, image_bytes: bytes, face: DetectedFace) -> RawEmbedding:
        payload = image_bytes + repr((face.x, face.y, face.w, face.h)).encode()
        seed = int.from_bytes(hashlib.sha256(payload).digest()[:8], "little")
        vector = np.random.default_rng(seed).normal(size=self.dim).astype(np.float32)
        crop = Image.new("RGB", (CROP_SIZE, CROP_SIZE), (seed % 256, 90, 140))
        return RawEmbedding(vector, _jpeg(crop))


class FileHashError(ValueError):
    """A model file does not match the sha256 in config. It is not loaded."""


def _check_sha256(path: Path, expected: str) -> None:
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected.lower():
        raise FileHashError(f"model file {path.name} does not match its sha256 in config")


def _to_bgr(image_bytes: bytes) -> NDArray[np.uint8]:
    with Image.open(io.BytesIO(image_bytes)) as image:
        # The camera rotation goes into the pixels first: a sideways face is not found.
        upright = ImageOps.exif_transpose(image).convert("RGB")
    return np.asarray(upright, dtype=np.uint8)[:, :, ::-1].copy()


class OpenCvFaceEngine:
    """YuNet (detect) and SFace (embed) on CPU, through OpenCV (spike S3)."""

    def __init__(self, settings: Settings) -> None:
        self._cv2: Any = import_module("cv2")
        _check_sha256(settings.faces_yunet_path, settings.faces_yunet_sha256)
        _check_sha256(settings.faces_sface_path, settings.faces_sface_sha256)
        self._detector: Any = self._cv2.FaceDetectorYN.create(
            str(settings.faces_yunet_path), "", (320, 320), score_threshold=settings.faces_score_min
        )
        self._recogniser: Any = self._cv2.FaceRecognizerSF.create(
            str(settings.faces_sface_path), ""
        )

    def detect(self, image_bytes: bytes) -> list[DetectedFace]:
        image = _to_bgr(image_bytes)
        height, width = image.shape[:2]
        scale = min(1.0, DETECT_MAX_SIDE / max(height, width))
        if scale < 1.0:
            image = self._cv2.resize(image, (int(width * scale), int(height * scale)))
        self._detector.setInputSize((image.shape[1], image.shape[0]))
        _, rows = self._detector.detect(image)
        # Undo the shrink: the face size rule is about the original photo (ADR 0009).
        return [_to_face(row, 1.0 / scale) for row in (rows if rows is not None else [])]

    def embed(self, image_bytes: bytes, face: DetectedFace) -> RawEmbedding:
        image = _to_bgr(image_bytes)
        crop = self._recogniser.alignCrop(image, _to_row(face))
        vector = np.asarray(self._recogniser.feature(crop), dtype=np.float32).reshape(-1)
        ok, jpeg = self._cv2.imencode(".jpg", crop, [self._cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            raise ValueError("the face crop could not be encoded")
        return RawEmbedding(vector, bytes(jpeg.tobytes()))


def _to_face(row: Any, factor: float) -> DetectedFace:
    values = [float(v) * factor for v in row[:14]]
    points = tuple((values[4 + 2 * i], values[5 + 2 * i]) for i in range(LANDMARK_COUNT))
    return DetectedFace(values[0], values[1], values[2], values[3], float(row[14]), points)


def _to_row(face: DetectedFace) -> NDArray[np.float32]:
    flat = [v for point in face.landmarks for v in point]
    return np.array([face.x, face.y, face.w, face.h, *flat, face.score], dtype=np.float32)


__all__ = [
    "CROP_SIZE",
    "DetectedFace",
    "FaceDetector",
    "FaceEmbedder",
    "FaceEngine",
    "FaceParams",
    "FakeFaceEngine",
    "FileHashError",
    "FoundFace",
    "OpenCvFaceEngine",
    "RawEmbedding",
    "face_quality",
    "find_faces",
]
