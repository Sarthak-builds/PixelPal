import contextlib

import keyring
import pytest
from keyring.errors import PasswordDeleteError

from pixelpal.security.keys import KEYRING_USER, KeyringStore, generate_key, recovery_code


def test_generate_key_returns_64_hex_characters_when_called() -> None:
    key = generate_key()

    assert len(key) == 64
    assert int(key, 16) >= 0


def test_recovery_code_has_groups_of_four_when_key_is_encoded() -> None:
    # 32 bytes of zeros is 52 base32 characters ("A" x 52): a known literal, not recomputed.
    code = recovery_code("00" * 32)

    assert code == "-".join(["AAAA"] * 13)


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
