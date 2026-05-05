from __future__ import annotations

from pathlib import Path

import pytest

from app.services.crypto_service import DecryptionError, decrypt_bytes, decrypt_file, encrypt_bytes, encrypt_file
from app.services.vault_format import unpack_vault

PASSWORD = "BezpieczneHaslo123"


def test_encrypt_decrypt_round_trip() -> None:
    plaintext = b"tajne dane" * 20

    vault_payload = encrypt_bytes(plaintext, PASSWORD, "plik.txt")
    decrypted, original_name = decrypt_bytes(vault_payload, PASSWORD)

    assert decrypted == plaintext
    assert original_name == "plik.txt"


def test_detects_tampering() -> None:
    plaintext = b"abc" * 100
    vault_payload = bytearray(encrypt_bytes(plaintext, PASSWORD, "plik.txt"))

    vault_payload[-1] ^= 0x01

    with pytest.raises(DecryptionError):
        decrypt_bytes(bytes(vault_payload), PASSWORD)


def test_rejects_wrong_password() -> None:
    vault_payload = encrypt_bytes(b"sekret", PASSWORD, "plik.txt")

    with pytest.raises(DecryptionError):
        decrypt_bytes(vault_payload, "ZleHaslo123")


def test_unique_nonce_for_each_encryption() -> None:
    data = b"identyczna zawartosc" * 30

    payload_a = encrypt_bytes(data, PASSWORD, "plik.bin")
    payload_b = encrypt_bytes(data, PASSWORD, "plik.bin")

    metadata_a, _, _ = unpack_vault(payload_a)
    metadata_b, _, _ = unpack_vault(payload_b)

    assert payload_a != payload_b
    assert metadata_a.nonce != metadata_b.nonce


def test_filename_not_exposed_in_header() -> None:
    payload = encrypt_bytes(b"dane", PASSWORD, "jawna_nazwa.png")
    _, _, header = unpack_vault(payload)

    assert b"jawna_nazwa.png" not in header


def test_file_round_trip(tmp_path: Path) -> None:
    source = tmp_path / "wejscie.bin"
    encrypted = tmp_path / "wejscie.vault"
    decrypted = tmp_path / "wyjscie.bin"

    source.write_bytes(b"plik testowy" * 64)

    encrypt_file(source, encrypted, PASSWORD)
    original_name = decrypt_file(encrypted, decrypted, PASSWORD)

    assert original_name == "wejscie.bin"
    assert decrypted.read_bytes() == source.read_bytes()
