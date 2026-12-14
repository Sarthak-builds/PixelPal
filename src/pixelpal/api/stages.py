"""Display names for the processing steps. Presentation only: the stage ids are owned by jobs_common.

Naming rule: two words, Title Case, "<what it works on> <what it produces>" (Face Grouping, not
"AI faces"). The purpose line says what the step is for, in one sentence, without tool names.
"""

# ruff: noqa: E501
from typing import NamedTuple


class StageInfo(NamedTuple):
    id: str
    name: str
    purpose: str


PIPELINE = (
    StageInfo(
        "scan", "Library Scan", "Finds your photo files and gives each one a permanent fingerprint."
    ),
    StageInfo(
        "exif",
        "Metadata Extraction",
        "Reads the date, time, and GPS position saved inside each photo.",
    ),
    StageInfo(
        "thumb",
        "Preview Generation",
        "Makes small previews so browsing stays fast. Sensitive photos get a blurred one.",
    ),
    StageInfo(
        "embed_img",
        "Visual Indexing",
        "Turns each photo into numbers so a search can find look-alikes.",
    ),
    StageInfo("faces", "Face Grouping", "Finds faces and groups the same person across years."),
    StageInfo(
        "ocr", "Text Recognition", "Reads printed text in photos, such as signs, cards, and papers."
    ),
    StageInfo(
        "docs", "Document Detection", "Spots ID cards and papers, and keeps only masked numbers."
    ),
    StageInfo("places", "Place Resolution", "Matches GPS positions to real places, offline."),
    StageInfo(
        "embed_txt", "Text Indexing", "Makes the text found in photos searchable by meaning."
    ),
    StageInfo(
        "consolidate",
        "Memory Consolidation",
        "Joins everything into people, trips, places, and facts, each linked to its photos.",
    ),
)
BY_ID = {stage.id: stage for stage in PIPELINE}
