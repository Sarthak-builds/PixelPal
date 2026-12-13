"""Store the ids behind each answer (spec 07, ticket 7.10). No query text, no names."""

import json
from datetime import datetime

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.query.types import PlanResult
from pixelpal.times import utc_text


def store_answer(conn: sqlcipher3.Connection, now: datetime, intent: str, plan: PlanResult) -> int:
    """Return the answer id. It is the `provenance_id` of the rendered Answer."""
    cursor = conn.execute(
        load_sql("internal/insert_answer.sql"),
        (
            utc_text(now),
            intent,
            json.dumps(list(plan.episode_ids)),
            json.dumps(list(plan.fact_ids)),
            json.dumps(list(plan.photo_ids)),
        ),
    )
    assert cursor.lastrowid is not None
    return int(cursor.lastrowid)
