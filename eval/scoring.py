"""Score one arm answer against the gold of one question (ADR 0016, spec 09, ticket 9.6).

Every score is in [0, 1]. An answer kind the arm cannot produce scores 0.0 and is never
skipped, so an arm is not rewarded for silence. An abstention scores 1.0 only when the gold
is `none`; an abstention on a question with a gold answer scores 0.0.

Text golds (`text` kind) come in two forms. A yes/no gold matches the first word of the
answer text. A gold that is a world id (`poi_*` or `p_*`) matches the id set the arm returns
exactly. A place or person name matches when the answer text contains it (case-insensitive).
"""

from datetime import UTC, datetime

from eval.baseline_a0 import ArmAnswer
from eval.generator.questions import Question
from eval.metrics.retrieval import jaccard, recall_at_k

PHOTO_RECALL_K = 10


def score_answer(question: Question, answer: ArmAnswer) -> float:
    if question.gold_kind == "none":
        return 1.0 if answer.abstained else 0.0
    if answer.abstained:
        return 0.0
    kind = question.gold_kind
    if kind == "person_set":
        return jaccard(answer.person_ids, question.gold)
    if kind == "poi_set":
        return jaccard(answer.poi_ids, question.gold)
    if kind == "photo_set":
        return recall_at_k(answer.photo_ids, question.gold, PHOTO_RECALL_K)
    if kind == "count":
        return 1.0 if str(answer.count) == question.gold[0] else 0.0
    if kind == "datetime":
        return _same_utc_date(answer.datetime_iso, question.gold[0])
    if kind == "text":
        return _score_text(answer, question.gold[0])
    return 0.0


def _same_utc_date(answer_iso: str | None, gold_iso: str) -> float:
    if answer_iso is None:
        return 0.0
    answer_date = _as_utc(answer_iso).date()
    return 1.0 if answer_date == _as_utc(gold_iso).date() else 0.0


def _as_utc(iso_text: str) -> datetime:
    """A naive time is read as UTC: the DB stores UTC text (the `_utc` naming rule)."""
    parsed = datetime.fromisoformat(iso_text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _score_text(answer: ArmAnswer, gold: str) -> float:
    if gold in ("yes", "no"):
        words = answer.text.strip().lower().split()
        return 1.0 if words and words[0].strip(".,!") == gold else 0.0
    if gold.startswith("poi_"):
        return 1.0 if set(answer.poi_ids) == {gold} else 0.0
    if gold.startswith("p_"):
        return 1.0 if set(answer.person_ids) == {gold} else 0.0
    return 1.0 if gold.lower() in answer.text.lower() else 0.0
