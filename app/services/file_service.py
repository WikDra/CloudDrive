from __future__ import annotations

from pathlib import Path


def suggest_encrypt_output_path(source_path: str | Path) -> Path:
    source = Path(source_path)
    return source.with_suffix(source.suffix + ".vault")


def suggest_decrypt_output_path(source_path: str | Path) -> Path:
    source = Path(source_path)
    if source.suffix == ".vault":
        return source.with_suffix("")
    return source.with_suffix(source.suffix + ".decrypted")
