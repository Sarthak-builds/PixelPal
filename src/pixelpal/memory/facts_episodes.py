"""Facts from episodes, places, and the confirmed home (ADR 0013, ADR 0018; architecture.md 7.4).

`companion_of` and `visits` count episodes. `home_area` exists only after the owner confirmed
the home. One derivation row per run, keyed by the input, so a run on unchanged input writes
nothing. Subject is the owner (the confirmed self); objects are ids, never names or coordinates.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.derivations import add_lineage, record_derivation
from pixelpal.memory.facts import FactDraft, upsert_fact
from pixelpal.memory.home_persist import confirmed_home_payload
from pixelpal.memory.predicates import (
    COMPANION_OF,
    HOME_AREA,
    PREDICATES,
    VISITS,
)

STEP = "facts_episodes"
VERSION = "1"
MIN_COMPANION_DAYS = 2  # start value: three episodes on one day are one outing, not a habit


@dataclass(frozen=True)
class _Candidate:
    predicate: str
    obj: str
    support: int
    first: str  # earliest evidence time, UTC text
    evidence: list[tuple[str, str]]  # (kind, id) rows the fact came from
    tier: str = "deterministic"


def _photos(conn: sqlcipher3.Connection, episode_ids: object) -> list[tuple[str, str]]:
    """Link a fact to the photos of its episodes: provenance reaches photo hashes in one step."""
    eps = json.dumps(sorted(int(i) for i in str(episode_ids).split(",")))
    rows = conn.execute(load_sql("internal/select_episode_photo_hashes.sql"), {"eps": eps})
    return [("photo", r[0]) for r in rows.fetchall()]


def _companions(conn: sqlcipher3.Connection, owner: int) -> list[_Candidate]:
    rows = conn.execute(load_sql("internal/select_companion_candidates.sql"), {"self": owner})
    return [
        _Candidate(COMPANION_OF, f"person:{r[0]}", r[1], r[3], _photos(conn, r[4]))
        for r in rows.fetchall()
        if r[2] >= MIN_COMPANION_DAYS
    ]


def _visits(conn: sqlcipher3.Connection) -> list[_Candidate]:
    rows = conn.execute(load_sql("internal/select_visit_candidates.sql")).fetchall()
    return [_Candidate(VISITS, f"place:{r[0]}", r[1], r[2], _photos(conn, r[3])) for r in rows]


def _home(conn: sqlcipher3.Connection) -> list[_Candidate]:
    payload = confirmed_home_payload(conn)
    if payload is None:
        return []
    hashes = [str(h) for h in payload["evidence"]]  # type: ignore[attr-defined]
    first = conn.execute(
        load_sql("internal/select_first_taken.sql"), {"hashes": json.dumps(hashes)}
    )
    taken = first.fetchone()[0]
    if taken is None:
        return []
    key = str(payload["key"])[:12]
    support = int(str(payload["distinct_nights"]))
    evidence = [("photo", h) for h in hashes]
    return [_Candidate(HOME_AREA, f"home:{key}", support, taken, evidence, tier="user")]


def derive_episode_facts(conn: sqlcipher3.Connection, *, now: datetime) -> int:
    """Write the facts whose gate holds. Returns the number written or extended."""
    row = conn.execute(load_sql("internal/select_self_person.sql")).fetchone()
    if row is None:
        return 0
    owner = int(row[0])
    candidates = [*_companions(conn, owner), *_visits(conn), *_home(conn)]
    wanted = [c for c in candidates if c.support >= PREDICATES[c.predicate].min_support]
    digest = hashlib.sha256(
        json.dumps([owner, [(c.predicate, c.obj, c.support, c.first) for c in wanted]]).encode()
    ).hexdigest()
    derivation = record_derivation(conn, STEP, VERSION, {"owner": owner}, digest, now=now)
    if derivation is None:
        return 0
    written = 0
    for candidate in wanted:
        draft = FactDraft(
            subject=f"person:{owner}",
            predicate=candidate.predicate,
            object=candidate.obj,
            valid_from=datetime.fromisoformat(candidate.first),
            valid_to=None,
            support_count=candidate.support,
            confidence=_confidence(candidate),
            trust_tier=candidate.tier,
            derivation_id=derivation,
        )
        fact_id = upsert_fact(conn, draft, PREDICATES, now=now)
        if fact_id is not None:
            add_lineage(conn, derivation, ("fact", str(fact_id)), candidate.evidence)
            written += 1
    return written


def _confidence(candidate: _Candidate) -> float:
    """Start value: reaches 1.0 at twice the gate; the gate itself gives 0.5 (the commit floor)."""
    need = PREDICATES[candidate.predicate].min_support
    return 1.0 if candidate.tier == "user" else min(1.0, candidate.support / (2 * need))
