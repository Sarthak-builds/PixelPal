"""Wizard recovery page: show the code once, then check three retyped groups (spec 12)."""

from conftest import Wizard

from pixelpal.security.keys import recovery_code
from pixelpal.setup.state import Step

KEY = "ab" * 32
CODE = recovery_code(KEY)
GROUPS = CODE.split("-")


def _session(wizard: Wizard) -> str:
    return wizard.client.cookies["pp_session"]


def _right_answers(wizard: Wizard) -> dict[str, str]:
    positions = wizard.ctx.challenges[_session(wizard)].positions
    return {f"g{n}": GROUPS[p - 1] for n, p in enumerate(positions, start=1)}


def _start(wizard: Wizard) -> None:
    wizard.keys.set_key(KEY)
    wizard.ctx.store.set_step(Step.RECOVERY)


def test_code_is_shown_in_groups_when_key_exists(wizard: Wizard) -> None:
    _start(wizard)
    r = wizard.client.get("/setup/recovery")
    assert r.status_code == 200
    assert CODE in r.text
    assert len(GROUPS) == 13 and all(len(group) == 4 for group in GROUPS)


def test_page_has_no_store_header_when_shown(wizard: Wizard) -> None:
    _start(wizard)
    r = wizard.client.get("/setup/recovery")
    assert r.headers["cache-control"] == "no-store"


def test_verify_advances_when_groups_match(wizard: Wizard) -> None:
    _start(wizard)
    wizard.client.get("/setup/recovery")
    r = wizard.client.post("/setup/recovery/verify", data=_right_answers(wizard))
    assert r.status_code == 204
    assert r.headers["hx-redirect"] == "/setup/models"
    assert wizard.ctx.store.step() is Step.MODELS


def test_verify_refuses_when_group_is_wrong_and_does_not_echo_it(wizard: Wizard) -> None:
    _start(wizard)
    wizard.client.get("/setup/recovery")
    answers = _right_answers(wizard)
    answers["g1"] = "ZZZZ"
    r = wizard.client.post("/setup/recovery/verify", data=answers)
    assert r.status_code == 422
    assert "These groups do not match. Check your paper copy." in r.text
    assert "ZZZZ" not in r.text
    assert wizard.ctx.store.step() is Step.RECOVERY


def test_same_challenge_is_reused_when_page_reloads(wizard: Wizard) -> None:
    _start(wizard)
    wizard.client.get("/setup/recovery")
    first = wizard.ctx.challenges[_session(wizard)]
    wizard.client.get("/setup/recovery")
    assert wizard.ctx.challenges[_session(wizard)] == first


def test_code_is_not_shown_after_the_step_is_passed(wizard: Wizard) -> None:
    _start(wizard)
    wizard.ctx.store.set_step(Step.MODELS)
    r = wizard.client.get("/setup/recovery", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/setup/models"
    assert CODE not in r.text


def test_code_is_not_in_any_verify_response(wizard: Wizard) -> None:
    _start(wizard)
    wizard.client.get("/setup/recovery")
    wrong = dict(_right_answers(wizard), g2="ZZZZ")
    bad = wizard.client.post("/setup/recovery/verify", data=wrong)
    good = wizard.client.post("/setup/recovery/verify", data=_right_answers(wizard))
    assert CODE not in bad.text
    assert CODE not in good.text
    assert all(group not in bad.text for group in GROUPS)


def test_missing_key_gives_conflict_message_when_page_loads(wizard: Wizard) -> None:
    wizard.ctx.store.set_step(Step.RECOVERY)
    r = wizard.client.get("/setup/recovery")
    assert r.status_code == 409
    assert "No key found: go back to the data location step" in r.text


def test_challenge_holds_no_code_text_when_page_loads(wizard: Wizard) -> None:
    _start(wizard)
    wizard.client.get("/setup/recovery")
    challenge = wizard.ctx.challenges[_session(wizard)]
    assert CODE not in repr(challenge)
    assert all(group not in repr(challenge) for group in GROUPS)
