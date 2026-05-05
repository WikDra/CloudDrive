from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets
from typing import Final

PASSWORD_HASH_SCHEME: Final[str] = "pbkdf2_sha256"
PASSWORD_HASH_ITERATIONS: Final[int] = 390_000
PASSWORD_MIN_LENGTH: Final[int] = 8
PASSWORD_SALT_BYTES: Final[int] = 16
TOKEN_BYTES: Final[int] = 32


def _encode_bytes(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _decode_bytes(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def hash_password(password: str, *, iterations: int = PASSWORD_HASH_ITERATIONS) -> str:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(
            f"Password must have at least {PASSWORD_MIN_LENGTH} characters."
        )
    if iterations <= 0:
        raise ValueError("Password hash iterations must be positive.")

    salt = secrets.token_bytes(PASSWORD_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return (
        f"{PASSWORD_HASH_SCHEME}${iterations}$"
        f"{_encode_bytes(salt)}${_encode_bytes(digest)}"
    )


def verify_password(password: str, encoded_password: str) -> bool:
    try:
        scheme, iterations_text, salt_text, digest_text = encoded_password.split("$", 3)
    except ValueError:
        return False

    if scheme != PASSWORD_HASH_SCHEME:
        return False

    try:
        iterations = int(iterations_text)
        salt = _decode_bytes(salt_text)
        expected_digest = _decode_bytes(digest_text)
    except (ValueError, binascii.Error):
        return False

    if len(password) < PASSWORD_MIN_LENGTH or iterations <= 0:
        return False

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def generate_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def digest_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()