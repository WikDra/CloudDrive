from __future__ import annotations

from pathlib import Path


class LocalBlobStorage:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def initialize(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def blob_path(self, user_id: int, file_id: str) -> Path:
        return self.base_dir / str(user_id) / f"{file_id}.blob"

    def save(self, user_id: int, file_id: str, payload: bytes) -> Path:
        path = self.blob_path(user_id, file_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        return path

    def read(self, user_id: int, file_id: str) -> bytes:
        path = self.blob_path(user_id, file_id)
        if not path.exists():
            raise FileNotFoundError(path)
        return path.read_bytes()

    def delete(self, user_id: int, file_id: str) -> None:
        path = self.blob_path(user_id, file_id)
        if path.exists():
            path.unlink()