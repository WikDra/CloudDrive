from __future__ import annotations

import os
from pathlib import Path
import struct

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app.services.vault_format import VaultMetadata, build_header, pack_vault, unpack_vault

KEY_LENGTH = 32
SALT_LENGTH = 16
NONCE_LENGTH = 12
MIN_PASSWORD_LENGTH = 8
DEFAULT_PBKDF2_ITERATIONS = 390_000


class DecryptionError(ValueError):
    """Raised when vault decryption cannot be authenticated."""


def _pack_plaintext_payload(data: bytes, original_filename: str) -> bytes:
    filename_bytes = original_filename.encode("utf-8")
    if not filename_bytes:
        raise ValueError("Original filename cannot be empty.")
    if len(filename_bytes) > 65_535:
        raise ValueError("Original filename is too long.")

    return struct.pack(">H", len(filename_bytes)) + filename_bytes + data


def _unpack_plaintext_payload(payload: bytes) -> tuple[bytes, str]:
    if len(payload) < 2:
        raise DecryptionError("Decrypted payload is too short.")

    filename_len = struct.unpack(">H", payload[:2])[0]
    if len(payload) < 2 + filename_len:
        raise DecryptionError("Decrypted payload is truncated.")

    filename_bytes = payload[2 : 2 + filename_len]
    try:
        original_filename = filename_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DecryptionError("Filename inside decrypted payload is invalid.") from exc

    if not original_filename:
        raise DecryptionError("Filename inside decrypted payload is empty.")

    return payload[2 + filename_len :], original_filename


def _validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must have at least {MIN_PASSWORD_LENGTH} characters."
        )


def derive_key(password: str, salt: bytes, iterations: int) -> bytes:
    _validate_password(password)
    if iterations < 100_000:
        raise ValueError("PBKDF2 iterations are too low.")

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_LENGTH,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(password.encode("utf-8"))


def encrypt_bytes(
    data: bytes,
    password: str,
    original_filename: str,
    iterations: int = DEFAULT_PBKDF2_ITERATIONS,
) -> bytes:
    _validate_password(password)

    salt = os.urandom(SALT_LENGTH)
    nonce = os.urandom(NONCE_LENGTH)
    key = derive_key(password, salt, iterations)

    metadata = VaultMetadata(
        iterations=iterations,
        salt=salt,
        nonce=nonce,
    )

    header = build_header(metadata)
    plaintext_payload = _pack_plaintext_payload(data, original_filename)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext_payload, header)
    return pack_vault(metadata, ciphertext)


def decrypt_bytes(vault_bytes: bytes, password: str) -> tuple[bytes, str]:
    _validate_password(password)

    metadata, ciphertext, header = unpack_vault(vault_bytes)
    key = derive_key(password, metadata.salt, metadata.iterations)

    try:
        plaintext_payload = AESGCM(key).decrypt(metadata.nonce, ciphertext, header)
    except InvalidTag as exc:
        raise DecryptionError(
            "Decryption failed. Wrong password or file was modified."
        ) from exc

    return _unpack_plaintext_payload(plaintext_payload)


def encrypt_file(
    source_path: str | Path,
    target_path: str | Path,
    password: str,
    iterations: int = DEFAULT_PBKDF2_ITERATIONS,
) -> None:
    source = Path(source_path)
    target = Path(target_path)

    payload = source.read_bytes()
    vault_payload = encrypt_bytes(payload, password, source.name, iterations)
    target.write_bytes(vault_payload)


def decrypt_file(source_path: str | Path, target_path: str | Path, password: str) -> str:
    source = Path(source_path)
    target = Path(target_path)

    vault_payload = source.read_bytes()
    plaintext, original_filename = decrypt_bytes(vault_payload, password)
    target.write_bytes(plaintext)
    return original_filename
