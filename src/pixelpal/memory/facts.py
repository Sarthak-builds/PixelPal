"""Bi-temporal facts (ADR 0013; architecture.md section 7.4).

Call these inside one writer job. A fact is never edited in place; see `upsert_fact`.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import NewType

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.predicates import MIN_CONFIDENCE, Cardinality, Predicate
from pixelpal.times import utc_text

FactId = NewType("FactId", int)


@dataclass(frozen=True)
class FactDraft:
    subject: str
    predicate: str
    object: str
    valid_from: datetime
    valid_to: datetime | None
    support_count: int
    confidence: float
    trust_tier: str
    derivation_id: int | None = None


@dataclass(frozen=True)
class Fact:
    id: FactId
    subject: str
    predicate: str
    object: str
    valid_from: datetime
    valid_to: datetime | None
    recorded_at: datetime
    expired_at: datetime | None
    support_count: int
    confidence: float
    trust_tier: str


def is_blocked(conn: sqlcipher3.Connection, subject: str, predicate: str, obj: str) -> bool:
    """True when the owner's newest answer for this triple is a rejection (ADR 0013)."""
    params = {"subject": subject, "predicate": predicate, "object": obj}
    row = conn.execute(load_sql("internal/select_fact_block.sql"), params).fetchone()
    return row is not None and row[0] == "reject_fact"


def fact_key(draft: FactDraft) -> str:
    """Truncated SHA-256 of subject, predicate, object and the day of `valid_from`."""
    day = draft.valid_from.date().isoformat()
    raw = f"{draft.subject}|{draft.predicate}|{draft.object}|{day}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def upsert_fact(
    conn: sqlcipher3.Connection,
    draft: FactDraft,
    registry: Mapping[str, Predicate],
    *,
    now: datetime,
) -> FactId | None:
    key = fact_key(draft)
    live = conn.execute(load_sql("internal/select_live_fact_by_key.sql"), (key,)).fetchone()
    if live is not None:
        conn.execute(
            load_sql("internal/extend_fact.sql"),
            {"support": draft.support_count, "valid_to": _text(draft.valid_to), "id": live[0]},
        )
        return FactId(live[0])
    predicate = registry.get(draft.predicate)
    if not _passes_gate(draft, predicate):
        return None
    if is_blocked(conn, draft.subject, draft.predicate, draft.object):
        return None
    row = conn.execute(
        load_sql("internal/insert_fact.sql"),
        (
            key,
            draft.subject,
            draft.predicate,
            draft.object,
            utc_text(draft.valid_from),
            _text(draft.valid_to),
            utc_text(now),
            draft.support_count,
            draft.confidence,
            draft.trust_tier,
            draft.derivation_id,
        ),
    ).fetchone()
    new_id = FactId(row[0])
    if predicate is not None and predicate.cardinality is Cardinality.ONE:
        _close_superseded(conn, draft, new_id, now)
    return new_id


def _passes_gate(draft: FactDraft, predicate: Predicate | None) -> bool:
    return (
        predicate is not None
        and draft.support_count >= predicate.min_support
        and draft.confidence >= MIN_CONFIDENCE
    )


def _close_superseded(
    conn: sqlcipher3.Connection, draft: FactDraft, new_id: FactId, now: datetime
) -> None:
    conn.execute(
        load_sql("internal/close_superseded_facts.sql"),
        {
            "valid_from": utc_text(draft.valid_from),
            "now": utc_text(now),
            "new_id": new_id,
            "subject": draft.subject,
            "predicate": draft.predicate,
        },
    )


def _text(moment: datetime | None) -> str | None:
    return None if moment is None else utc_text(moment)


def current_facts(conn: sqlcipher3.Connection, *, at: datetime) -> list[Fact]:
    rows = conn.execute(load_sql("internal/select_current_facts.sql"), {"at": utc_text(at)})
    return [_fact(row) for row in rows.fetchall()]


def facts_as_known(
    conn: sqlcipher3.Connection, *, known_at: datetime, valid_at: datetime
) -> list[Fact]:
    params = {"known_at": utc_text(known_at), "valid_at": utc_text(valid_at)}
    rows = conn.execute(load_sql("internal/select_facts_as_known.sql"), params)
    return [_fact(row) for row in rows.fetchall()]


def _fact(row: tuple[object, ...]) -> Fact:
    return Fact(
        id=FactId(int(str(row[0]))),
        subject=str(row[1]),
        predicate=str(row[2]),
        object=str(row[3]),
        valid_from=_moment(row[4]),
        valid_to=None if row[5] is None else _moment(row[5]),
        recorded_at=_moment(row[6]),
        expired_at=None if row[7] is None else _moment(row[7]),
        support_count=int(str(row[8])),
        confidence=float(str(row[9])),
        trust_tier=str(row[10]),
    )


def _moment(value: object) -> datetime:
    return datetime.fromisoformat(str(value))
