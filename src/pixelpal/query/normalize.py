"""Normalize a query (ADR 0014): NFKC, lowercase, no possessives, common Hinglish words to English.

English and Hinglish in Latin script only. `kal` is not mapped: it means yesterday or tomorrow,
so the time resolver must not guess it.
"""

import re
import unicodedata

_POSSESSIVE = re.compile(r"['’]s\b")
_HINGLISH = {
    "mera": "my",
    "meri": "my",
    "mere": "my",
    "saath": "with",
    "kaun": "who",
    "kab": "when",
    "kahan": "where",
    "kitne": "how many",
    "kitni": "how many",
    "pichle": "last",
    "pichla": "last",
    "hafte": "week",
    "mahine": "month",
    "saal": "year",
}
_WORD = re.compile(r"\w+|\W+")


def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).lower()
    folded = _POSSESSIVE.sub("", folded)
    mapped = "".join(_HINGLISH.get(part, part) for part in _WORD.findall(folded))
    return re.sub(r"\s+", " ", mapped).strip()
