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

_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bwho (was|were)\b.*\bwith\b|\bwith whom\b"), "who_with"),
    (re.compile(r"\bwhen did i last (see|meet|visit)\b|\blast seen\b"), "last_seen_person"),
    (re.compile(r"\bwhere (was|were) i\b|\bwhere did i go\b"), "where_was_i"),
    (
        re.compile(
            r"\b(find|show|dikhao|dhoondo)\b.*\b(aadhaar|pan card|passport|licence|license)\b"
            r"|\b(aadhaar|pan card|passport|licence|license)\b.*\b(find|show|dikhao|dhoondo)\b"
        ),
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


def classify(text: str, embedder: Embedder, config: IntentConfig) -> IntentResult:
    rule_intent = _match_rule(text)
    if rule_intent is not None:
        # A rule is exact, so it gets the top score; nothing is measured for it.
        return IntentResult(intent=rule_intent, score=1.0, margin=1.0, source="rule")
    names, centroids = _centroids(embedder, load_prototypes())
    intent, score, margin = _best_match(text, embedder, names, centroids)
    if score < config.min_score or margin < config.min_margin:
        return IntentResult(intent="find_photos", score=score, margin=margin, source="fallback")
    return IntentResult(intent=intent, score=score, margin=margin, source="centroid")
