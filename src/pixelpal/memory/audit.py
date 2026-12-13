"""The append-only audit log (ADR 0015; architecture.md section 9).

A row holds time, route, a keyed HMAC of the request, a result count and a status. It never holds
query text, photo content, names or a PIN. Call these inside one writer job.
"""

import hashlib
import hmac
from datetime import datetime
from typing import Literal

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.times import utc_text

AuditEvent = Literal["reveal", "pin_failed", "pin_set", "forget"]


def request_hmac(hmac_key: bytes, route: str, request: str = "") -> str:
    """A keyed tag of the request, so two rows for one request match but reveal nothing."""
    return hmac.new(hmac_key, f"{route}\0{request}".encode(), hashlib.sha256).hexdigest()


def write_audit(
    conn: sqlcipher3.Connection,
    event: AuditEvent,
    now: datetime,
    *,
    route: str,
    hmac_key: bytes,
    request: str = "",
    result_count: int = 0,
    status: str,
) -> None:
    conn.execute(
        load_sql("internal/insert_audit.sql"),
        (
            utc_text(now),
            event,
            route,
            request_hmac(hmac_key, route, request),
            result_count,
            status,
        ),
    )
