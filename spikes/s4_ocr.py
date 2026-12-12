"""Spike S4: run OCR engines on fake cards. Throwaway; never imported by src/.

Raw OCR text must never reach logs or test output (ADR 0009), so callers get
booleans and counts, not the text itself.
"""
from functools import cache
from pathlib import Path

from s4_cards import Card


@cache
def _engine(name: str):
    if name == "rapidocr":
        from rapidocr import RapidOCR

        return RapidOCR()
    if name == "paddleocr":
        from paddleocr import PaddleOCR

        return PaddleOCR(
            ocr_version="PP-OCRv5",
            device="cpu",
            enable_mkldnn=False,  # oneDNN kernel crashes on this Windows CPU build
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
        )
    if name == "rapidocr_hindi":
        from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

        return RapidOCR(params={
            "Rec.lang_type": LangRec.DEVANAGARI,
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
        })
    if name in ("paddleocr_mobile", "paddleocr_hindi"):
        from paddleocr import PaddleOCR

        names = (
            {"text_detection_model_name": "PP-OCRv5_mobile_det",
             "text_recognition_model_name": "PP-OCRv5_mobile_rec"}
            if name == "paddleocr_mobile" else {"lang": "hi"}
        )
        return PaddleOCR(ocr_version="PP-OCRv5", device="cpu", enable_mkldnn=False,
                         use_doc_orientation_classify=False, use_doc_unwarping=False,
                         use_textline_orientation=False, **names)
    raise ValueError(f"unknown engine: {name}")


def read_lines(engine: str, image_path: Path) -> list[str]:
    ocr = _engine(engine)
    if engine.startswith("rapidocr"):
        result = ocr(str(image_path))
        return list(result.txts or [])
    results = ocr.predict(str(image_path))
    return [text for page in results for text in page["rec_texts"]]


def _squash(text: str) -> str:
    return "".join(text.split()).upper()


def fields_found(card: Card, lines: list[str]) -> dict[str, bool]:
    """Which expected fields appear in the OCR lines (spaces and case ignored)."""
    haystack = _squash("".join(lines))
    return {
        name: _squash(expected) in haystack
        for name, expected in card.fields.items()
        if name != "watermark"
    }


def number_found(card: Card, lines: list[str]) -> bool:
    return fields_found(card, lines)["number"]
