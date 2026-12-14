"""Find ID-number candidates in text (regex part), check their checksum, and classify documents.

Pure functions. No DB, no log, no clock. Code here never puts a raw number in an error message.
Verhoeff is the checksum that UIDAI uses for Aadhaar (Verhoeff 1969). It catches every single-digit
error and every swap of two neighbouring digits.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

if TYPE_CHECKING:
    from pixelpal.config import Settings

IdKind = Literal["aadhaar", "pan", "passport", "driving_licence"]
DocumentType = Literal["aadhaar", "passport", "pan", "driving_licence", "other", "none"]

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
# Indian passport number: one letter and seven digits. Driving licence: state code, RTO code, year
# of issue, serial (15 characters, with optional space or dash). Patterns only: no checksum exists,
# so a hit alone never makes a document type (see `classify_document`). They are masked anyway.
_PASSPORT_RE = re.compile(r"(?<![A-Z0-9])[A-Z][0-9]{7}(?![0-9])")
_LICENCE_RE = re.compile(r"(?<![A-Z0-9])[A-Z]{2}[ -]?[0-9]{2}[ -]?(?:19|20)[0-9]{9}(?![0-9])")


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
    found = (
        _find_aadhaar(text)
        + _find_long_runs(text)
        + _find_spaced_runs(text)
        + _find_pan(text)
        + _find_pattern_only(text)
    )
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


def _find_pattern_only(text: str) -> list[IdCandidate]:
    out = [
        IdCandidate("passport", m.start(), m.end(), m.group()) for m in _PASSPORT_RE.finditer(text)
    ]
    for m in _LICENCE_RE.finditer(text):
        out.append(
            IdCandidate("driving_licence", m.start(), m.end(), re.sub(r"[ -]", "", m.group()))
        )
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


# --- Document type (spec 04, ticket 4.2) -------------------------------------------------------
# Keywords are matched in the MASKED text, casefolded. They are generic title words printed on the
# card. Hindi words are the common printed forms; OCR of Hindi is not measured (ADR 0017).
_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "aadhaar": (
        "aadhaar",
        "आधार",
        "uidai",
        "unique identification authority",
        "भारतीय विशिष्ट पहचान",
    ),
    "pan": (
        "income tax department",
        "permanent account number",
        "आयकर विभाग",
        "स्थायी लेखा संख्या",
    ),
    "passport": ("passport", "पासपोर्ट", "republic of india", "भारत गणराज्य"),
    "driving_licence": (
        "driving licence",
        "driving license",
        "ड्राइविंग लाइसेंस",
        "चालक अनुज्ञप्ति",
    ),
}
# Words that fit any card of the government. They can only make a photo `other`.
_GENERIC_KEYWORDS = ("government of india", "भारत सरकार", "identity card", "पहचान पत्र")
# Only a very tight pattern is strong enough alone (PAN: five letters, four digits, one letter).
# An Aadhaar checksum is not: about 1 in 10 random 12-digit numbers passes it (phone numbers with
# +91, payment and order numbers), so a real gallery of screenshots produced many false cards.
# Aadhaar needs a text keyword too (real-gallery finding, 2026-12-14).
_NUMBER_STRONG: frozenset[str] = frozenset({"pan"})
_TYPE_ORDER = ("aadhaar", "pan", "passport", "driving_licence")  # also the tie-break order


@dataclass(frozen=True)
class DocParams:
    """The numbers of the document rules. They come from `Settings` (`docs_*`)."""

    image_sim_min: float
    conf_min: float
    other_min: float
    w_number_strong: float
    w_number_weak: float
    w_keyword_first: float
    w_keyword_extra: float
    w_keyword_max: float
    w_image: float

    @classmethod
    def from_settings(cls, settings: "Settings") -> "DocParams":
        return cls(
            image_sim_min=settings.docs_image_sim_min,
            conf_min=settings.docs_conf_min,
            other_min=settings.docs_other_min,
            w_number_strong=settings.docs_w_number_strong,
            w_number_weak=settings.docs_w_number_weak,
            w_keyword_first=settings.docs_w_keyword_first,
            w_keyword_extra=settings.docs_w_keyword_extra,
            w_keyword_max=settings.docs_w_keyword_max,
            w_image=settings.docs_w_image,
        )


@dataclass(frozen=True)
class IdDetection:
    """One row of `id_detections`: masked number and keyed HMAC only. Never the raw number."""

    kind: str
    masked_number: str
    number_hmac: str


@dataclass(frozen=True)
class DocumentResult:
    doc_type: DocumentType
    confidence: float
    signals: tuple[str, ...]  # names of the rules that fired. No text from the photo.
    masked_number: str | None  # set only for a typed document that has a number
    number_hmac: str | None


def classify_document(
    masked_text: str,
    detections: list[IdDetection],
    image_signal: float | None,
    *,
    params: DocParams,
) -> DocumentResult:
    """Decide the document type from keywords, number kinds, and the image similarity.

    `image_signal` is the cosine similarity of the photo vector to the prototype text vector, or
    None when there is no vector. It never creates a type alone: it only adds to other evidence.
    """
    folded = masked_text.casefold()
    image_ok = image_signal is not None and image_signal >= params.image_sim_min
    scored = [_score_type(t, folded, detections, image_ok, params) for t in _TYPE_ORDER]
    best = max(scored, key=lambda item: item[0])  # max keeps the first of equal scores
    generic = _score_generic(folded, image_ok, params)
    if best[0] >= params.conf_min:
        return _typed(best[1], best[0], best[2], detections)
    top = max(best[0], generic[0])
    if top >= params.other_min:
        signals = best[2] if best[0] >= generic[0] else generic[1]
        return DocumentResult("other", round(top, 4), signals, None, None)
    return DocumentResult("none", round(top, 4), (), None, None)


def _keyword_score(hits: int, params: DocParams) -> float:
    if hits == 0:
        return 0.0
    extra = params.w_keyword_extra * (hits - 1)
    return min(params.w_keyword_max, params.w_keyword_first + extra)


def _score_type(
    doc_type: str,
    folded: str,
    detections: list[IdDetection],
    image_ok: bool,
    params: DocParams,
) -> tuple[float, str, tuple[str, ...]]:
    signals: list[str] = []
    score = 0.0
    if any(d.kind == doc_type for d in detections):
        strong = doc_type in _NUMBER_STRONG
        score += params.w_number_strong if strong else params.w_number_weak
        signals.append(f"number:{doc_type}")
    hits = sum(1 for word in _TYPE_KEYWORDS[doc_type] if word in folded)
    if hits:
        score += _keyword_score(hits, params)
        signals.append(f"keywords:{hits}")
    if image_ok and score > 0:
        score += params.w_image
        signals.append("image")
    return min(score, 1.0), doc_type, tuple(signals)


def _score_generic(folded: str, image_ok: bool, params: DocParams) -> tuple[float, tuple[str, ...]]:
    hits = sum(1 for word in _GENERIC_KEYWORDS if word in folded)
    if not hits:
        return 0.0, ()
    score = _keyword_score(hits, params)
    signals = [f"generic_keywords:{hits}"]
    if image_ok:
        score += params.w_image
        signals.append("image")
    return min(score, 1.0), tuple(signals)


def _typed(
    doc_type: str, score: float, signals: tuple[str, ...], detections: list[IdDetection]
) -> DocumentResult:
    # Same kind twice (two numbers of one kind in a photo): the smaller HMAC wins, so a re-run
    # picks the same one.
    own = sorted((d for d in detections if d.kind == doc_type), key=lambda d: d.number_hmac)
    number = own[0] if own else None
    return DocumentResult(
        cast(DocumentType, doc_type),
        round(score, 4),
        signals,
        number.masked_number if number else None,
        number.number_hmac if number else None,
    )
