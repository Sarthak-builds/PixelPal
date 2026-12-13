"""`holds_*` facts: the confirmed self person holds a document (ADR 0013; architecture.md 7.4).

The object is `document:<id>`, never a number, not even a masked one. Call inside one writer job.
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.derivations import add_lineage, record_derivation
from pixelpal.memory.facts import FactDraft, upsert_fact
from pixelpal.memory.predicates import HOLDS_MIN_CONFIDENCE, HOLDS_PREDICATES, PREDICATES

STEP = "holds_facts"
VERSION = "1"


@dataclass
class _Candidate:
    document_id: int
    doc_type: str
    confidence: float = 0.0
    first_seen: str | None = None
    hashes: list[str] = field(default_factory=list)


def derive_holds_facts(conn: sqlcipher3.Connection, *, now: datetime) -> int:
    """Write one fact per eligible document. Returns the number of facts written or extended."""
    row = conn.execute(load_sql("internal/select_self_person.sql")).fetchone()
    if row is None:
        return 0
    subject = f"person:{row[0]}"
    candidates = _eligible(_load_candidates(conn))
    derivation_id = record_derivation(
        conn,
        STEP,
        VERSION,
        {"min_confidence": HOLDS_MIN_CONFIDENCE},
        _input_hash(subject, candidates),
        now=now,
    )
    if derivation_id is None:
        return 0
    written = 0
    for item in candidates:
        draft = FactDraft(
            subject=subject,
            predicate=HOLDS_PREDICATES[item.doc_type],
            object=f"document:{item.document_id}",
            valid_from=datetime.fromisoformat(str(item.first_seen)),
            valid_to=None,
            support_count=1,
            confidence=item.confidence,
            trust_tier="deterministic",
            derivation_id=derivation_id,
        )
        fact_id = upsert_fact(conn, draft, PREDICATES, now=now)
        if fact_id is not None:
            add_lineage(
                conn, derivation_id, ("fact", str(fact_id)), [("photo", h) for h in item.hashes]
            )
            written += 1
    return written


def _load_candidates(conn: sqlcipher3.Connection) -> list[_Candidate]:
    found: dict[int, _Candidate] = {}
    for doc_id, doc_type, confidence, taken, content_hash in conn.execute(
        load_sql("internal/select_holds_candidates.sql")
    ).fetchall():
        item = found.setdefault(doc_id, _Candidate(doc_id, doc_type))
        item.confidence = max(item.confidence, float(confidence))
        item.hashes.append(content_hash)
        if taken is not None and (item.first_seen is None or taken < item.first_seen):
            item.first_seen = taken
    return list(found.values())


def _eligible(candidates: list[_Candidate]) -> list[_Candidate]:
    # No first-seen time means no valid_from: the fact waits for a photo with a time.
    return [
        c
        for c in candidates
        if c.doc_type in HOLDS_PREDICATES
        and c.first_seen is not None
        and (c.doc_type == "aadhaar" or c.confidence >= HOLDS_MIN_CONFIDENCE)
    ]


def _input_hash(subject: str, candidates: list[_Candidate]) -> str:
    parts = [
        [c.document_id, c.doc_type, c.confidence, c.first_seen, sorted(c.hashes)]
        for c in sorted(candidates, key=lambda c: c.document_id)
    ]
    return hashlib.sha256(json.dumps([subject, parts]).encode()).hexdigest()
