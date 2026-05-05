from __future__ import annotations

from dataclasses import dataclass
import struct
from typing import Final

MAGIC: Final[bytes] = b"SVLT"
VERSION: Final[int] = 1
HEADER_STRUCT: Final[str] = ">4sBIBB"
HEADER_SIZE: Final[int] = struct.calcsize(HEADER_STRUCT)
MIN_CIPHERTEXT_SIZE: Final[int] = 16
MIN_ITERATIONS: Final[int] = 100_000


class VaultFormatError(ValueError):
    """Raised when a vault payload has invalid or unsupported format."""


@dataclass(frozen=True)
class VaultMetadata:
    iterations: int
    salt: bytes
    nonce: bytes
    version: int = VERSION


def build_header(metadata: VaultMetadata) -> bytes:
    if len(metadata.salt) > 255:
        raise VaultFormatError("Salt is too long for the current format.")
    if len(metadata.nonce) > 255:
        raise VaultFormatError("Nonce is too long for the current format.")
    if metadata.iterations < MIN_ITERATIONS:
        raise VaultFormatError("PBKDF2 iterations are below the supported minimum.")
    if metadata.version != VERSION:
        raise VaultFormatError(f"Unsupported vault version for writes: {metadata.version}")

    return struct.pack(
        HEADER_STRUCT,
        MAGIC,
        metadata.version,
        metadata.iterations,
        len(metadata.salt),
        len(metadata.nonce),
    ) + metadata.salt + metadata.nonce


def pack_vault(metadata: VaultMetadata, ciphertext: bytes) -> bytes:
    if len(ciphertext) < MIN_CIPHERTEXT_SIZE:
        raise VaultFormatError("Ciphertext payload is too short.")

    header = build_header(metadata)
    return header + ciphertext


def unpack_vault(vault_bytes: bytes) -> tuple[VaultMetadata, bytes, bytes]:
    if len(vault_bytes) < HEADER_SIZE + MIN_CIPHERTEXT_SIZE:
        raise VaultFormatError("Vault payload is too short.")

    header_fixed = vault_bytes[:HEADER_SIZE]
    magic, version, iterations, salt_len, nonce_len = struct.unpack(
        HEADER_STRUCT,
        header_fixed,
    )

    if magic != MAGIC:
        raise VaultFormatError("Unsupported file signature.")
    if version != VERSION:
        raise VaultFormatError(f"Unsupported vault version: {version}")
    if iterations < MIN_ITERATIONS:
        raise VaultFormatError("PBKDF2 iterations are invalid.")

    header_total_len = HEADER_SIZE + salt_len + nonce_len

    if len(vault_bytes) < header_total_len + MIN_CIPHERTEXT_SIZE:
        raise VaultFormatError("Vault payload is truncated.")

    cursor = HEADER_SIZE
    salt = vault_bytes[cursor : cursor + salt_len]
    cursor += salt_len

    nonce = vault_bytes[cursor : cursor + nonce_len]

    ciphertext = vault_bytes[header_total_len:]
    header_bytes = vault_bytes[:header_total_len]
    metadata = VaultMetadata(
        iterations=iterations,
        salt=salt,
        nonce=nonce,
        version=version,
    )
    return metadata, ciphertext, header_bytes
