from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Final

DEFAULT_APP_NAME: Final[str] = "cloud-vault"


def default_data_dir() -> Path:
    override = os.environ.get("CLOUD_VAULT_DATA_DIR")
    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "CloudVault"
        return Path.home() / "AppData" / "Local" / "CloudVault"

    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    if xdg_data_home:
        return Path(xdg_data_home) / DEFAULT_APP_NAME

    return Path.home() / ".local" / "share" / DEFAULT_APP_NAME


@dataclass(frozen=True, slots=True)
class WebAppSettings:
    data_dir: Path
    database_path: Path
    blobs_dir: Path
    session_ttl_seconds: int = 7 * 24 * 60 * 60
    password_iterations: int = 390_000

    @classmethod
    def from_data_dir(cls, data_dir: Path | None = None) -> "WebAppSettings":
        root = (data_dir or default_data_dir()).expanduser()
        return cls(
            data_dir=root,
            database_path=root / "cloud_vault.sqlite3",
            blobs_dir=root / "blobs",
        )