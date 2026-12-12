"""The database key: where it lives and how the owner can write it down (ADR 0005)."""

import base64
import re
import secrets
from typing import Protocol

import keyring

KEYRING_SERVICE = "pixelpal"
KEYRING_USER = "db-key"

_CODE_LETTERS = re.compile(r"[A-Z2-7]{52}")


class InvalidRecoveryCodeError(ValueError):
    """The typed recovery code is not a base32 form of a 32-byte key."""


class KeyStore(Protocol):
    """Where the key is kept. The real one is the OS keyring; tests use a fake."""

    def get_key(self) -> str | None: ...

    def set_key(self, key_hex: str) -> None: ...


class KeyringStore:
    """The Windows Credential Manager through the `keyring` library."""

    def __init__(self, service: str = KEYRING_SERVICE) -> None:
        self._service = service

    def get_key(self) -> str | None:
        return keyring.get_password(self._service, KEYRING_USER)

    def set_key(self, key_hex: str) -> None:
        keyring.set_password(self._service, KEYRING_USER, key_hex)


def generate_key() -> str:
    """A random 256-bit key as 64 hex characters."""
    return secrets.token_hex(32)


def recovery_code(key_hex: str) -> str:
    """The same key in base32 groups of 4, so a person can write it down and type it."""
    text = base64.b32encode(bytes.fromhex(key_hex)).decode("ascii").rstrip("=")
    return "-".join(text[i : i + 4] for i in range(0, len(text), 4))


def key_from_recovery_code(code: str) -> str:
    """The reverse of `recovery_code`: the 64-character hex key."""
    text = "".join(code.split()).replace("-", "").upper()
    # 32 bytes in base32 is exactly 52 letters (RFC 4648 alphabet: A-Z and 2-7).
    if not _CODE_LETTERS.fullmatch(text):
        raise InvalidRecoveryCodeError("the recovery code is not valid")
    key_hex = base64.b32decode(text + "====").hex()
    # 52 letters hold 260 bits for a 256-bit key: a typo in the spare bits must not pass.
    if recovery_code(key_hex).replace("-", "") != text:
        raise InvalidRecoveryCodeError("the recovery code is not valid")
    return key_hex
