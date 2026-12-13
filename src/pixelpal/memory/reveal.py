"""Reveal the original of a document: PIN check, audit row, then the file path (ADR 0015).

The path goes back to the caller only on success. It is never logged or printed. Runs inside one
writer job: the refusal and the audit rows must commit, so a refusal is a value, not an exception.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

import sqlcipher3

from pixelpal.memory.audit import write_audit
from pixelpal.memory.documents import present_file
from pixelpal.security.pin import PinParams, PinResult, verify_pin

REVEAL_ROUTE = "cli:doc-reveal"

RevealStatus = Literal["ok", "refused", "no_file"]


@dataclass(frozen=True)
class RevealOutcome:
    status: RevealStatus
    pin: PinResult
    path: Path | None  # set only when status is "ok"


def reveal_document(
    conn: sqlcipher3.Connection,
    document_id: int,
    pin: str,
    now: datetime,
    *,
    params: PinParams,
    hmac_key: bytes,
    route: str = REVEAL_ROUTE,
) -> RevealOutcome:
    """Check the PIN, write one `reveal` audit row, return the original file on success.

    `verify_pin` already audits each failed try. Raises `PinNotSetError` when no PIN is set.
    """
    result = verify_pin(conn, pin, now, params=params, hmac_key=hmac_key, route=route)
    request = f"document:{document_id}"  # the audit row keeps only a keyed tag of this
    if not result.ok:
        write_audit(
            conn, "reveal", now, route=route, hmac_key=hmac_key, request=request, status="refused"
        )
        return RevealOutcome("refused", result, None)
    path = present_file(conn, document_id)
    status: RevealStatus = "ok" if path is not None else "no_file"
    write_audit(
        conn,
        "reveal",
        now,
        route=route,
        hmac_key=hmac_key,
        request=request,
        result_count=int(path is not None),
        status=status,
    )
    return RevealOutcome(status, result, path)
