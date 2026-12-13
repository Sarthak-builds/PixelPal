"""The query log and stage timing (ADR 0020).

A row holds a keyed HMAC of the normalized query, the intent, slot ids (never the matched words),
per-stage timings, and the result count. Call `log_query` inside one writer job.
"""

import json
import time
from collections.abc import Sequence
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.audit import request_hmac
from pixelpal.query.runner import run_stages
from pixelpal.query.types import QueryState, Slots, Stage
from pixelpal.times import utc_text

ROUTE = "query"


def _slot_ids(slots: Slots) -> list[dict[str, object]]:
    every = (*slots.people, *slots.places, *slots.document_types)
    return [{"kind": s.kind, "id": s.id} for s in every]


def log_query(
    conn: sqlcipher3.Connection,
    now: datetime,
    hmac_key: bytes,
    normalized_query: str,
    intent: str,
    slots: Slots,
    timings_ms: dict[str, float],
    result_count: int,
) -> int:
    row = (
        utc_text(now),
        request_hmac(hmac_key, ROUTE, normalized_query),
        intent,
        json.dumps(_slot_ids(slots)),
        json.dumps(timings_ms),
        result_count,
    )
    cursor = conn.execute(load_sql("internal/insert_query_log.sql"), row)
    assert cursor.lastrowid is not None
    return int(cursor.lastrowid)


def run_timed(
    state: QueryState, stages: Sequence[tuple[str, Stage]]
) -> tuple[QueryState, dict[str, float]]:
    """Run the named stages like `run_stages`, and time each one in milliseconds."""
    timings: dict[str, float] = {}
    current = state
    for name, stage in stages:
        started = time.perf_counter()
        current = run_stages(current, [stage])
        timings[name] = (time.perf_counter() - started) * 1000.0
    return current, timings
