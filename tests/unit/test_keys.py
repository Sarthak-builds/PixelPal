import contextlib

import keyring
import pytest
from conftest import FakeKeyStore
from keyring.errors import PasswordDeleteError

from pixelpal.security.keys import (
    KEYRING_USER,
    InvalidRecoveryCodeError,
    KeyringStore,
    generate_key,
    get_or_create_hmac_key,
    key_from_recovery_code,
    recovery_code,
)


def test_generate_key_returns_64_hex_characters_when_called() -> None:
    key = generate_key()

    assert len(key) == 64
    assert int(key, 16) >= 0


def test_recovery_code_has_groups_of_four_when_key_is_encoded() -> None:
    # 32 bytes of zeros is 52 base32 characters ("A" x 52): a known literal, not recomputed.
    code = recovery_code("00" * 32)

    assert code == "-".join(["AAAA"] * 13)


def test_key_from_recovery_code_returns_key_when_typed_in_lower_case_with_spaces() -> None:
    key = "0123456789abcdef" * 4
    typed = recovery_code(key).lower().replace("-", " ")

    assert key_from_recovery_code(typed) == key


@pytest.mark.parametrize("bad", ["", "not a code!", "AAAA-AAAA", "1111-1111"])
def test_key_from_recovery_code_raises_clear_error_when_code_is_not_valid(bad: str) -> None:
    with pytest.raises(InvalidRecoveryCodeError):
        key_from_recovery_code(bad)


@pytest.mark.integration
def test_keyring_store_round_trips_key_when_os_keyring_is_available() -> None:
    # Uses a test-only service name, and always removes the entry afterwards.
    store = KeyringStore(service="pixelpal-test")
    try:
        store.set_key("ab" * 32)
        assert store.get_key() == "ab" * 32
    finally:
        # Never hide the real failure if set_key itself failed and nothing was stored.
        with contextlib.suppress(PasswordDeleteError):
            keyring.delete_password("pixelpal-test", KEYRING_USER)


def test_key_from_recovery_code_raises_when_spare_bits_of_last_letter_are_not_zero() -> None:
    # 52 letters carry 260 bits; the last 4 are spare. "B" (=1) sets a spare bit.
    typo = "-".join(["AAAA"] * 12 + ["AAAB"])

    with pytest.raises(InvalidRecoveryCodeError):
        key_from_recovery_code(typo)


def test_hmac_key_created_once_and_reused_when_store_is_empty() -> None:
    store = FakeKeyStore()

    first = get_or_create_hmac_key(store)
    second = get_or_create_hmac_key(store)

    assert len(first) == 32
    assert first == second
    assert store.key == first.hex()
