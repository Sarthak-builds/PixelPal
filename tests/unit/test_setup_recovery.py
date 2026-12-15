import dataclasses
import random

import pytest

from pixelpal.setup.recovery import Challenge, check_answers, groups, make_challenge

CODE = "ABCD-EFGH-IJKL-MNOP-QRST-UVWX-YZ23-4567-ABCD-EFGH-IJKL-MNOP-QRST"


def test_challenge_has_distinct_sorted_positions() -> None:
    challenge = make_challenge(CODE, random.Random(1), count=3)

    assert len(set(challenge.positions)) == 3
    assert challenge.positions == tuple(sorted(challenge.positions))
    assert all(1 <= p <= len(groups(CODE)) for p in challenge.positions)


def test_challenge_holds_no_code_text() -> None:
    challenge = make_challenge(CODE, random.Random(1))

    assert [f.name for f in dataclasses.fields(Challenge)] == ["positions"]
    assert all(group not in repr(challenge) for group in groups(CODE))


def test_answers_pass_when_groups_match() -> None:
    challenge = make_challenge(CODE, random.Random(2), count=3)
    answers = [groups(CODE)[p - 1] for p in challenge.positions]

    assert check_answers(CODE, challenge, answers) is True


def test_answers_fail_when_one_group_is_wrong() -> None:
    challenge = make_challenge(CODE, random.Random(2), count=3)
    answers = [groups(CODE)[p - 1] for p in challenge.positions]
    answers[1] = "ZZZZ"

    assert check_answers(CODE, challenge, answers) is False


def test_answers_ignore_case_and_spaces() -> None:
    challenge = make_challenge(CODE, random.Random(2), count=3)
    answers = [" ".join(groups(CODE)[p - 1].lower()) for p in challenge.positions]

    assert check_answers(CODE, challenge, answers) is True


def test_answers_fail_when_count_differs() -> None:
    challenge = make_challenge(CODE, random.Random(2), count=3)
    answers = [groups(CODE)[p - 1] for p in challenge.positions]

    assert check_answers(CODE, challenge, answers[:2]) is False


def test_challenge_is_repeatable_when_rng_seed_is_same() -> None:
    first = make_challenge(CODE, random.Random(7))
    second = make_challenge(CODE, random.Random(7))

    assert first == second


def test_make_challenge_rejects_short_code() -> None:
    with pytest.raises(ValueError):
        make_challenge("ABCD-EFGH", random.Random(1), count=3)
