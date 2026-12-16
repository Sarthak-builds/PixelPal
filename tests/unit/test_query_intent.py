import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from pixelpal.config import Settings
from pixelpal.query import intent as intent_module
from pixelpal.query.intent import (
    CLASSIFICATION_PREFIX,
    IntentConfig,
    IntentModels,
    classify,
    load_prototypes,
)
from pixelpal.query.types import INTENTS


class BagOfWordsEmbedder:
    """Deterministic fake: hash each lowercase word into one of 64 slots, sum, L2-normalise.

    The repo's FakeEmbedder hashes the whole string, so it gives no signal about shared words.
    This one makes text with common words close, which is what the centroid step needs.
    """

    dim = 64

    def embed_text(self, texts: list[str]) -> NDArray[np.float32]:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in text.removeprefix(CLASSIFICATION_PREFIX).lower().split():
                slot = int(hashlib.sha256(word.encode()).hexdigest(), 16) % self.dim
                out[row, slot] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return (out / np.maximum(norms, 1e-12)).astype(np.float32)


def test_regex_rule_wins_over_centroid() -> None:
    config = IntentConfig(min_score=0.55, min_margin=0.05)

    result = classify("how many photos of asha at the wedding", BagOfWordsEmbedder(), config)

    assert result.intent == "count_photos"
    assert result.source == "rule"


def test_nearest_centroid_picks_intent(monkeypatch: pytest.MonkeyPatch) -> None:
    prototypes = {
        "find_photos": ["photos of the beach", "show me photos from goa", "pictures of sunset"],
        "count_events": ["how many trips did i take", "count the episodes this month"],
        "timeline": ["what happened last week", "timeline of my whole year"],
    }
    monkeypatch.setattr(intent_module, "load_prototypes", lambda: prototypes)
    config = IntentConfig(min_score=0.55, min_margin=0.05)

    result = classify("photos of the beach in goa", BagOfWordsEmbedder(), config)

    assert result.intent == "find_photos"
    assert result.source == "centroid"
    assert result.margin > config.min_margin


def test_falls_back_to_find_photos_when_margin_low(monkeypatch: pytest.MonkeyPatch) -> None:
    prototypes = {"find_photos": ["photos of the beach"], "timeline": ["photos of the beach"]}
    monkeypatch.setattr(intent_module, "load_prototypes", lambda: prototypes)
    config = IntentConfig(min_score=0.55, min_margin=0.05)

    result = classify("photos of the beach", BagOfWordsEmbedder(), config)

    assert result.intent == "find_photos"
    assert result.source == "fallback"
    assert result.margin < config.min_margin
    assert result.score >= config.min_score


def test_falls_back_when_score_low(monkeypatch: pytest.MonkeyPatch) -> None:
    prototypes = {
        "find_photos": ["photos of the beach", "show me photos from goa"],
        "count_events": ["how many trips did i take", "count the episodes this month"],
        "timeline": ["what happened last week", "timeline of my whole year"],
    }
    monkeypatch.setattr(intent_module, "load_prototypes", lambda: prototypes)
    config = IntentConfig(min_score=0.99, min_margin=0.0)

    result = classify("xyzzy qwerty", BagOfWordsEmbedder(), config)

    assert result.intent == "find_photos"
    assert result.source == "fallback"
    assert result.score < config.min_score


def test_prototypes_file_has_15_to_20_per_intent() -> None:
    prototypes = load_prototypes()

    assert set(prototypes) == set(INTENTS) - {"out_of_scope"}
    for intent, queries in prototypes.items():
        assert 15 <= len(queries) <= 20, f"{intent} has {len(queries)} prototypes"


def test_calibration_set_scores_recorded() -> None:
    # Accuracy with the real embedding model is not measured. The fake embedder only shows that
    # the thresholds are plausible start values for the 44 held-out template queries.
    path = Path(__file__).parents[1] / "data" / "intent_calibration.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    held_out = data["held_out"]
    assert len(held_out) == 44

    embedder = BagOfWordsEmbedder()
    config = IntentConfig.from_settings(Settings())
    correct = sum(
        classify(case["text"], embedder, config).intent == case["intent"] for case in held_out
    )
    accuracy = correct / len(held_out)

    assert accuracy >= 0.8, f"held-out intent accuracy {accuracy:.2f} is below 0.80"


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("who was there this morning", "who_with"),
    ],
)
def test_rules_cover_common_phrasings_when_text_names_who(text: str, intent: str) -> None:
    result = classify(text, BagOfWordsEmbedder(), IntentConfig(min_score=0.55, min_margin=0.05))

    assert (result.intent, result.source) == (intent, "rule")


def test_gibberish_falls_back_when_no_word_matches_a_prototype() -> None:
    result = classify(
        "blorp zing wibble", BagOfWordsEmbedder(), IntentConfig(min_score=0.55, min_margin=0.05)
    )

    assert result.source == "fallback"


class CountingEmbedder(BagOfWordsEmbedder):
    """Counts embed_text calls: one call for the prototypes, one for each query."""

    def __init__(self) -> None:
        self.calls = 0

    def embed_text(self, texts: list[str]) -> NDArray[np.float32]:
        self.calls += 1
        return super().embed_text(texts)


def test_prototypes_are_embedded_once_when_models_are_shared() -> None:
    embedder = CountingEmbedder()
    config = IntentConfig(min_score=0.55, min_margin=0.05)
    models = IntentModels(embedder)

    for text in ("sunset photos", "beach photos", "birthday cake"):
        classify(text, embedder, config, models)

    assert embedder.calls == 1 + 3  # the prototypes once, then one call per query


def test_prototypes_are_not_embedded_when_a_rule_matches() -> None:
    embedder = CountingEmbedder()
    config = IntentConfig(min_score=0.55, min_margin=0.05)

    classify("how many times", embedder, config, IntentModels(embedder))

    assert embedder.calls == 0


@pytest.mark.parametrize(
    "text",
    [
        "how many photos do i have",
        "how many photos with asha",
        "how many pictures in 2025",
        "kitne photos hain",
        "count of photos in december",
    ],
)
def test_count_photos_rule_wins_when_text_counts_photos(text: str) -> None:
    result = classify(text, BagOfWordsEmbedder(), IntentConfig(min_score=0.55, min_margin=0.05))

    assert (result.intent, result.source) == ("count_photos", "rule")


def test_count_events_rule_stays_when_text_counts_times() -> None:
    result = classify(
        "how many times did i meet ravi",
        BagOfWordsEmbedder(),
        IntentConfig(min_score=0.55, min_margin=0.05),
    )

    assert (result.intent, result.source) == ("count_events", "rule")
