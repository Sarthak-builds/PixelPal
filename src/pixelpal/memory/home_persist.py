"""Home as a review item and as a confirmed fact (ADR 0018; ADR 0011 "self" pattern).

The proposal (`propose_home`) is only a question. Home exists for other code only after the owner
says yes: `confirmed_home` is the single read. It replays the append-only `corrections` rows in
id order, so a re-derivation of any other table cannot lose or change it.
No coordinate goes to a log or a message; they live in the encrypted DB only.
"""

import json

import sqlcipher3

from pixelpal.db.sql import load_sql
from pixelpal.memory.episodes_persist import load_segment_photos
from pixelpal.memory.home import HomeConfig, HomePoint, HomeProposal, propose_home
from pixelpal.memory.trips import HomeCentre

CONFIRM_HOME, REJECT_HOME = "confirm_home", "reject_home"


def proposal_key(proposal: HomeProposal) -> str:
    """Stable name of a cluster: its earliest night photo (an L0 content hash)."""
    return proposal.evidence_hashes[0]


def proposal_payload(proposal: HomeProposal) -> dict[str, object]:
    return {
        "key": proposal_key(proposal),
        "lat": proposal.lat,
        "lon": proposal.lon,
        "distinct_nights": proposal.distinct_nights,
        "photo_count": proposal.photo_count,
        "evidence": list(proposal.evidence_hashes),
    }


def _home_points(conn: sqlcipher3.Connection) -> list[HomePoint]:
    return [
        HomePoint(content_hash=p.content_hash, taken_at_utc=p.taken_at_utc, lat=p.lat, lon=p.lon)
        for p in load_segment_photos(conn)  # camera photos with a trusted time (5.5b rules)
        if p.lat is not None and p.lon is not None
    ]


def queue_home(conn: sqlcipher3.Connection, config: HomeConfig, now: str) -> int:
    """Open one `home` item for a new proposal. Returns 1 when opened, else 0.

    The unique (kind, dedupe_key) row stays after an answer, so a decided cluster is not asked
    again; a "no" is thus not re-proposed (ADR 0013).
    """
    proposal = propose_home(_home_points(conn), config)
    if proposal is None:
        return 0
    cursor = conn.execute(
        load_sql("internal/insert_review_item.sql"),
        ("home", proposal_key(proposal), json.dumps(proposal_payload(proposal)), now),
    )
    return int(cursor.rowcount)


def confirmed_home_payload(conn: sqlcipher3.Connection) -> dict[str, object] | None:
    """Payload of the latest confirmed home, or None. A later reject of it cancels it."""
    current: dict[str, object] | None = None
    for op, raw in conn.execute(load_sql("internal/select_home_corrections.sql")).fetchall():
        payload = json.loads(raw)
        if op == CONFIRM_HOME:
            current = payload
        elif current is not None and payload["key"] == current["key"]:
            current = None
    return current


def confirmed_home(conn: sqlcipher3.Connection) -> HomeCentre | None:
    """Centroid of the latest confirmed home, or None."""
    payload = confirmed_home_payload(conn)
    if payload is None:
        return None
    return HomeCentre(lat=float(str(payload["lat"])), lon=float(str(payload["lon"])))
