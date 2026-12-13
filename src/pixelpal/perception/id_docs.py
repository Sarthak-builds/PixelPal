"""Find ID-number candidates in text (regex part) and check their checksum.

Pure functions. No DB, no log, no clock. Code here never puts a raw number in an error message.
Verhoeff is the checksum that UIDAI uses for Aadhaar (Verhoeff 1969). It catches every single-digit
error and every swap of two neighbouring digits.
"""

import re
from dataclasses import dataclass
from typing import Literal

IdKind = Literal["aadhaar", "pan"]

# Verhoeff tables: d = dihedral group D5 product, p = position permutation.
_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

# OCR confuses these letters with digits. Applied only inside a candidate that looks like digits.
_CONFUSIONS = str.maketrans({"O": "0", "I": "1", "l": "1", "S": "5", "B": "8"})
_DIGIT_LIKE = "0-9OIlSB"
_MIN_TRUE_DIGITS = 8  # of 12; stops a word made of confusable letters from counting as a number
_PAN_MIN_TRUE_DIGITS = 2  # of 4; same reason, for words such as "BOSSBOSSBO"

# A digit neighbour means a longer number, so we skip it. A letter neighbour is allowed: OCR often
# glues a number to the word before it, and a skipped number would be stored raw.
_AADHAAR_RE = re.compile(
    rf"(?<![0-9])[{_DIGIT_LIKE}]{{4}}([ -]?)[{_DIGIT_LIKE}]{{4}}\1[{_DIGIT_LIKE}]{{4}}"
    r"(?![0-9])"
)
_LONG_RUN_RE = re.compile(r"[0-9]{13,}")  # too long for a plain number; windows are checked
# Digits joined by single spaces or dashes. A valid number may sit anywhere inside such a run.
_SPACED_RUN_RE = re.compile(r"(?<![0-9])[0-9](?:[ -]?[0-9])+(?![0-9])")
_AADHAAR_LEN = 12
_PAN_RE = re.compile(rf"(?<![0-9])[A-Z]{{5}}[{_DIGIT_LIKE}]{{4}}[A-Z](?![0-9])")


@dataclass(frozen=True, repr=False)
class IdCandidate:
    kind: IdKind
    start: int
    end: int
    value: str  # normalised number. Raw. Callers must hash or mask it, never log it.

    def __repr__(self) -> str:  # keeps the number out of tracebacks and test failure output
        return f"IdCandidate(kind={self.kind!r}, start={self.start}, end={self.end})"


def normalise_digits(text: str) -> str:
    return text.translate(_CONFUSIONS)


def verhoeff_valid(digits: str) -> bool:
    if not digits.isascii() or not digits.isdigit():
        return False
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def find_candidates(text: str) -> list[IdCandidate]:
    found = _find_aadhaar(text) + _find_long_runs(text) + _find_spaced_runs(text) + _find_pan(text)
    return _drop_overlaps(sorted(found, key=lambda c: (c.start, -c.end)))


def _drop_overlaps(sorted_found: list[IdCandidate]) -> list[IdCandidate]:
    # The masker rewrites spans left to right, so two spans must never share a character.
    kept: list[IdCandidate] = []
    for c in sorted_found:
        if not kept or c.start >= kept[-1].end:
            kept.append(c)
    return kept


def _find_aadhaar(text: str) -> list[IdCandidate]:
    out: list[IdCandidate] = []
    for m in _AADHAAR_RE.finditer(text):
        raw = re.sub(r"[ -]", "", m.group())
        if sum(ch.isdigit() for ch in raw) < _MIN_TRUE_DIGITS:
            continue
        value = normalise_digits(raw)
        if verhoeff_valid(value):
            out.append(IdCandidate("aadhaar", m.start(), m.end(), value))
    return out


def _find_long_runs(text: str) -> list[IdCandidate]:
    """A valid 12-digit window inside a run of 13 or more digits is still a number.

    Windows are taken left to right without overlap. Once one is masked, the digits that remain
    next to it no longer make a 12-digit run.
    """
    out: list[IdCandidate] = []
    for m in _LONG_RUN_RE.finditer(text):
        run, i = m.group(), 0
        while i + _AADHAAR_LEN <= len(run):
            window = run[i : i + _AADHAAR_LEN]
            if verhoeff_valid(window):
                out.append(
                    IdCandidate("aadhaar", m.start() + i, m.start() + i + _AADHAAR_LEN, window)
                )
                i += _AADHAAR_LEN
            else:
                i += 1
    return out


def _find_spaced_runs(text: str) -> list[IdCandidate]:
    """A valid 12-digit window inside a longer run split by single spaces or dashes.

    The window may start at any digit and use any grouping. Same left-to-right rule as long runs.
    """
    out: list[IdCandidate] = []
    for m in _SPACED_RUN_RE.finditer(text):
        positions = [m.start() + i for i, ch in enumerate(m.group()) if ch.isdigit()]
        if len(positions) < _AADHAAR_LEN or len(positions) == len(m.group()):
            continue  # too short, or no separator: the long-run finder covers it
        digits = "".join(text[p] for p in positions)
        i = 0
        while i + _AADHAAR_LEN <= len(digits):
            window = digits[i : i + _AADHAAR_LEN]
            if verhoeff_valid(window):
                end = positions[i + _AADHAAR_LEN - 1] + 1
                out.append(IdCandidate("aadhaar", positions[i], end, window))
                i += _AADHAAR_LEN
            else:
                i += 1
    return out


def _find_pan(text: str) -> list[IdCandidate]:
    out: list[IdCandidate] = []
    for m in _PAN_RE.finditer(text):
        raw = m.group()
        if sum(ch.isdigit() for ch in raw[5:9]) < _PAN_MIN_TRUE_DIGITS:
            continue
        value = raw[:5] + normalise_digits(raw[5:9]) + raw[9]
        out.append(IdCandidate("pan", m.start(), m.end(), value))
    return out
