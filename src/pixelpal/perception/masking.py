"""Mask ID numbers in text before any write (ADR 0001, architecture.md §6).

`mask_ids` is a pure function. The caller passes the HMAC key; this module never reads env, a
keyring, a file or the DB. The output holds the masked text and one keyed HMAC per detected number,
so the same number can be matched later without storing it. Raw numbers never go into the output,
a log, or an exception message.
"""

import hashlib
import hmac

from pydantic import BaseModel, ConfigDict

from pixelpal.perception.id_docs import IdCandidate, IdKind, find_candidates

_KEEP = 4  # last characters left visible, as in UIDAI masked Aadhaar


class Detection(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: IdKind
    start: int  # span in the ORIGINAL text
    end: int
    hmac_hex: str
    masked: str  # the masked form that replaces the number in the text


class MaskedText(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    detections: list[Detection]


def mask_ids(text: str, *, hmac_key: bytes) -> MaskedText:
    if not hmac_key:
        raise ValueError("hmac_key must not be empty")
    candidates = find_candidates(text)
    detections = [_detect(c, hmac_key) for c in candidates]
    parts: list[str] = []
    pos = 0
    for c in candidates:
        parts.append(text[pos : c.start])
        parts.append(_mask(c))
        pos = c.end
    parts.append(text[pos:])
    return MaskedText(text="".join(parts), detections=detections)


def _detect(c: IdCandidate, key: bytes) -> Detection:
    # The kind is part of the message, so an Aadhaar and a PAN never share a tag.
    digest = hmac.new(key, f"{c.kind}:{c.value}".encode(), hashlib.sha256).hexdigest()
    return Detection(kind=c.kind, start=c.start, end=c.end, hmac_hex=digest, masked=_mask(c))


def _mask(c: IdCandidate) -> str:
    tail = c.value[-_KEEP:]
    if c.kind == "aadhaar":
        return f"XXXX XXXX {tail}"
    return "X" * (len(c.value) - _KEEP) + tail
