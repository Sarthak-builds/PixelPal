"""Derivation records (ADR 0013; architecture.md section 4.2).

One row per step run. The same (step, version, input_hash) is recorded once: a second call returns
None, and the caller then writes zero output rows. Call these inside one writer job.
"""

import json
from collections.abc import Iterable
from datetime import datetime
from typing import NewType

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.times import utc_text

DerivationId = NewType("DerivationId", int)


def record_derivation(
    conn: sqlcipher3.Connection,
    step: str,
    version: str,
    params: dict[str, object],
    input_hash: str,
    *,
    now: datetime,
) -> DerivationId | None:
    row = conn.execute(
        load_sql("internal/insert_derivation.sql"),
        (step, version, json.dumps(params, sort_keys=True), input_hash, utc_text(now)),
    ).fetchone()
    return None if row is None else DerivationId(row[0])


def add_lineage(
    conn: sqlcipher3.Connection,
    derivation_id: DerivationId,
    output: tuple[str, str],
    inputs: Iterable[tuple[str, str]],
) -> None:
    """Link one output (kind, id) to each input (kind, id) under one derivation."""
    conn.executemany(
        load_sql("internal/insert_lineage.sql"),
        [(*output, *source, derivation_id) for source in inputs],
    )
