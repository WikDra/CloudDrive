from __future__ import annotations

import pytest

from app.services.vault_format import (
    VaultFormatError,
    VaultMetadata,
    pack_vault,
    unpack_vault,
)


def test_pack_and_unpack_round_trip() -> None:
    metadata = VaultMetadata(
        iterations=390_000,
        salt=b"1" * 16,
        nonce=b"2" * 12,
    )
    ciphertext = b"c" * 64

    payload = pack_vault(metadata, ciphertext)
    parsed_metadata, parsed_ciphertext, aad = unpack_vault(payload)

    assert parsed_metadata == metadata
    assert parsed_ciphertext == ciphertext
    assert payload.startswith(aad)


def test_rejects_invalid_magic() -> None:
    metadata = VaultMetadata(
        iterations=390_000,
        salt=b"1" * 16,
        nonce=b"2" * 12,
    )
    payload = pack_vault(metadata, b"c" * 32)
    tampered = b"XXXX" + payload[4:]

    with pytest.raises(VaultFormatError):
        unpack_vault(tampered)


def test_rejects_too_short_ciphertext() -> None:
    metadata = VaultMetadata(
        iterations=390_000,
        salt=b"1" * 16,
        nonce=b"2" * 12,
    )

    with pytest.raises(VaultFormatError):
        pack_vault(metadata, b"short")
