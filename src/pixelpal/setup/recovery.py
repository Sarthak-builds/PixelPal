"""Recovery-code challenge: ask the owner for a few groups, never the whole code.

The challenge holds only group numbers. The code itself is passed in on each check,
so a challenge can be stored or sent to the browser without leaking the code.
"""

import hmac
import random
import secrets
from collections.abc import Sequence
from dataclasses import dataclass

GROUP_LENGTH = 4


@dataclass(frozen=True)
class Challenge:
    """Which groups to ask for. 1-based, distinct, sorted. No code text."""

    positions: tuple[int, ...]


def groups(code: str) -> list[str]:
    """Split a recovery code on '-' into upper-case groups."""
    return code.upper().split("-")


def make_challenge(code: str, rng: random.Random | None = None, count: int = 3) -> Challenge:
    """Pick `count` distinct group numbers. The default rng is the OS random source."""
    total = len(groups(code))
    if total < count:
        raise ValueError("the recovery code has fewer groups than the challenge needs")
    picker = rng if rng is not None else secrets.SystemRandom()
    positions = picker.sample(range(1, total + 1), count)
    return Challenge(positions=tuple(sorted(positions)))


def _clean(answer: str) -> str:
    """Drop spaces and dashes so the owner can type the group loosely."""
    return answer.replace(" ", "").replace("-", "").upper()


def check_answers(code: str, challenge: Challenge, answers: Sequence[str]) -> bool:
    """True when every answered group matches the code at its challenged position."""
    if len(answers) != len(challenge.positions):
        return False
    known = groups(code)
    # Compare every group even after a mismatch, so timing does not show which one failed.
    results = []
    for position, answer in zip(challenge.positions, answers, strict=True):
        cleaned = _clean(answer)
        if len(cleaned) != GROUP_LENGTH:
            return False
        results.append(hmac.compare_digest(known[position - 1], cleaned))
    return all(results)
