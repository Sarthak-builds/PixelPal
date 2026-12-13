"""OCR with a gate (ADR 0007, 0009; architecture.md section 6).

Pure contract: image bytes in, text lines out. No DB, no paths. The gate is ONE text-box detector
pass: recognition runs only when the detector finds at least `min_boxes` boxes. The real engine
sits behind the `OcrEngine` Protocol; unit tests use `FakeOcrEngine`, which imports no model.
rapidocr and onnxruntime are an optional extra (`uv sync --extra ocr`), imported only when the
real engine is built.

OCR text is raw: it may hold an ID number. This module never logs it. The caller must mask it
(`mask_ids`) before any write.
"""

from dataclasses import dataclass
from importlib import import_module
from typing import Any, Protocol

import numpy as np

from pixelpal.config import Settings
from pixelpal.perception.embedder import decode_image


@dataclass(frozen=True)
class TextBox:
    """An axis-aligned box in pixels: left, top, right, bottom."""

    left: int
    top: int
    right: int
    bottom: int


class OcrEngine(Protocol):
    name: str  # stored in photo_text.engine
    languages: str  # stored in photo_text.language, for example "en,hi"

    def detect_boxes(self, image_bytes: bytes) -> list[TextBox]: ...

    def recognise(self, image_bytes: bytes, boxes: list[TextBox]) -> list[str]: ...


def read_text(engine: OcrEngine, image_bytes: bytes, *, min_boxes: int) -> list[str]:
    """Raw text lines of a photo, or [] when the gate says the photo has too little text."""
    boxes = engine.detect_boxes(image_bytes)
    if len(boxes) < min_boxes:
        return []
    return engine.recognise(image_bytes, boxes)


class FakeOcrEngine:
    """Deterministic stand-in. `lines_by_image` maps image bytes to the lines it "contains"."""

    name = "fake"
    languages = "en,hi"

    def __init__(self, lines_by_image: dict[bytes, list[str]]) -> None:
        self._lines = lines_by_image
        self.detect_calls = 0
        self.recognise_calls = 0

    def detect_boxes(self, image_bytes: bytes) -> list[TextBox]:
        self.detect_calls += 1
        return [
            TextBox(0, i * 10, 100, i * 10 + 9)
            for i, _ in enumerate(self._lines.get(image_bytes, []))
        ]

    def recognise(self, image_bytes: bytes, boxes: list[TextBox]) -> list[str]:
        self.recognise_calls += 1
        return list(self._lines.get(image_bytes, []))[: len(boxes)]


class RapidOcrEngine:
    """RapidOCR on CPU (spike S4). One recogniser: the Devanagari model also reads Latin text."""

    name = "rapidocr"

    def __init__(self, settings: Settings) -> None:
        rapidocr = import_module("rapidocr")
        params: dict[str, Any] = {"Global.log_level": "error"}
        if settings.ocr_devanagari_rec_model:
            # An owner-chosen model file. Never a hard-coded id (ADR 0009).
            params["Rec.model_path"] = settings.ocr_devanagari_rec_model
            self.languages = settings.ocr_languages
        else:
            self.languages = "en"
        self._engine: Any = rapidocr.RapidOCR(params=params)

    def detect_boxes(self, image_bytes: bytes) -> list[TextBox]:
        result = self._engine(_to_array(image_bytes), use_det=True, use_cls=False, use_rec=False)
        if result.boxes is None:
            return []
        return [_bounding_box(points) for points in result.boxes]

    def recognise(self, image_bytes: bytes, boxes: list[TextBox]) -> list[str]:
        image = decode_image(image_bytes)
        lines: list[str] = []
        for box in boxes:
            crop = np.asarray(image.crop((box.left, box.top, box.right, box.bottom)))
            result = self._engine(crop, use_det=False, use_cls=False, use_rec=True)
            lines.extend(result.txts or [])
        return lines


def _to_array(image_bytes: bytes) -> np.ndarray[Any, Any]:
    return np.asarray(decode_image(image_bytes))


def _bounding_box(points: Any) -> TextBox:
    xs = [float(p[0]) for p in points]
    ys = [float(p[1]) for p in points]
    return TextBox(int(min(xs)), int(min(ys)), int(max(xs)) + 1, int(max(ys)) + 1)


__all__ = ["FakeOcrEngine", "OcrEngine", "RapidOcrEngine", "TextBox", "read_text"]
