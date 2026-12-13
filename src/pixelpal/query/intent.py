"""Intent (spec 07 ticket 7.5; ADR 0014, architecture.md section 8 step 3).

Order: hard regex rules, then nearest centroid over prototype queries, then a fallback to
`find_photos`. `out_of_scope` is never chosen here; ticket 7.13 answers it after fact search.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from pixelpal.config import Settings
from pixelpal.perception.embedder import Embedder, Vectors

# One manual task prefix for prototypes and query, as architecture.md section 8 step 3 says.
CLASSIFICATION_PREFIX = "task: classification | query: "
DATA_DIR = Path(__file__).parent / "data"

_DOCUMENT = (
    r"(aadhaar|aadhar|adhaar|pan card|pan|passport|driving licen[cs]e|licen[cs]e|dl|documents?)"
)
_FIND = r"(find|show|dikhao|dhoondo|where is|where's|where are)"
_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\bwho (was|were)\b.*\bwith\b|\bwith whom\b|\bwho (was|were) (there|around|present)\b"
        ),
        "who_with",
    ),
    (re.compile(r"\bwhen did i last (see|meet|visit)\b|\blast seen\b"), "last_seen_person"),
    (re.compile(r"\bwhere (was|were) i\b|\bwhere did i go\b"), "where_was_i"),
    (
        re.compile(rf"\b{_FIND}\b.*\b{_DOCUMENT}\b|\b{_DOCUMENT}\b.*\b{_FIND}\b"),
        "find_document",
    ),
    (re.compile(r"\bhow many\b|\bcount\b|\bkitne\b|\bkitni\b"), "count_events"),
    (re.compile(r"\btimeline\b|\bwhat happened\b|\bwhat did i do\b"), "timeline"),
    (re.compile(r"\btell me about\b|\babout\b|\bke baare mein\b|\bbatao\b"), "about_entity"),
)


@dataclass(frozen=True)
class IntentResult:
    intent: str
    score: float
    margin: float
    source: Literal["rule", "centroid", "fallback"]


@dataclass(frozen=True)
class IntentConfig:
    min_score: float
    min_margin: float

    @classmethod
    def from_settings(cls, settings: Settings) -> "IntentConfig":
        return cls(min_score=settings.intent_min_score, min_margin=settings.intent_min_margin)


def _match_rule(text: str) -> str | None:
    lowered = text.lower()
    for pattern, intent in _RULES:
        if pattern.search(lowered):
            return intent
    return None


def load_prototypes() -> dict[str, list[str]]:
    """Read the prototype queries. Found next to this module, so it works from any worktree."""
    path = DATA_DIR / "prototypes.json"
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("prototypes.json must hold an object of intent to list of queries")
    return {str(intent): [str(query) for query in queries] for intent, queries in raw.items()}


def _centroids(
    embedder: Embedder, prototypes: dict[str, list[str]]
) -> tuple[tuple[str, ...], Vectors]:
    """Average the L2-normalised prototype vectors per intent, then re-normalise each mean."""
    names = tuple(sorted(prototypes))
    texts = [CLASSIFICATION_PREFIX + query for name in names for query in prototypes[name]]
    vectors = np.asarray(embedder.embed_text(texts), dtype=np.float32)
    rows: list[NDArray[np.float32]] = []
    start = 0
    for name in names:
        block = vectors[start : start + len(prototypes[name])]
        start += len(prototypes[name])
        mean = block.mean(axis=0)
        norm = float(np.linalg.norm(mean))
        if norm == 0.0:
            raise ValueError(f"prototypes of {name!r} average to a zero vector")
        rows.append((mean / norm).astype(np.float32))
    return names, np.stack(rows)


class IntentModels:
    """The intent centroids, built once when first needed (a rule match never builds them).

    One holder per process: `pp ask` pays the cost once; `pp serve` pays it at the first query.
    """

    def __init__(self, embedder: Embedder) -> None:
        self._embedder = embedder
        self._built: tuple[tuple[str, ...], Vectors] | None = None

    def get(self) -> tuple[tuple[str, ...], Vectors]:
        if self._built is None:
            self._built = _centroids(self._embedder, load_prototypes())
        return self._built


def _best_match(
    text: str, embedder: Embedder, names: tuple[str, ...], centroids: Vectors
) -> tuple[str, float, float]:
    if len(names) < 2:
        raise ValueError("nearest centroid needs at least two intents to give a margin")
    query = np.asarray(embedder.embed_text([CLASSIFICATION_PREFIX + text]), dtype=np.float32)[0]
    query = query / np.linalg.norm(query)
    scores = centroids @ query  # vectors are unit length, so this is the cosine
    ranked = np.argsort(scores)[::-1]
    best = float(scores[ranked[0]])
    second = float(scores[ranked[1]])
    return names[int(ranked[0])], best, best - second


def classify(
    text: str, embedder: Embedder, config: IntentConfig, models: IntentModels | None = None
) -> IntentResult:
    rule_intent = _match_rule(text)
    if rule_intent is not None:
        # A rule is exact, so it gets the top score; nothing is measured for it.
        return IntentResult(intent=rule_intent, score=1.0, margin=1.0, source="rule")
    names, centroids = (models or IntentModels(embedder)).get()
    intent, score, margin = _best_match(text, embedder, names, centroids)
    if score < config.min_score or margin < config.min_margin:
        return IntentResult(intent="find_photos", score=score, margin=margin, source="fallback")
    return IntentResult(intent=intent, score=score, margin=margin, source="centroid")
