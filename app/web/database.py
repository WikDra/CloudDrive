from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import sqlite3
from pathlib import Path


def _utc_now_timestamp() -> int:
    return int(datetime.now(tz=timezone.utc).timestamp())


def _timestamp_to_datetime(timestamp: int) -> datetime:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc)


@dataclass(frozen=True, slots=True)
class UserRecord:
    id: int
    username: str
    password_hash: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class FolderRecord:
    id: str
    user_id: int
    parent_id: str | None
    name: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class FileRecord:
    id: str
    user_id: int
    folder_id: str | None
    display_name: str
    content_type: str
    size_bytes: int
    created_at: datetime


class AppDatabase:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS folders (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    parent_id TEXT,
                    name TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY(parent_id) REFERENCES folders(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS files (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    folder_id TEXT,
                    display_name TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY(folder_id) REFERENCES folders(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
                CREATE INDEX IF NOT EXISTS idx_folders_user_id ON folders(user_id);
                CREATE INDEX IF NOT EXISTS idx_folders_parent_id ON folders(parent_id);
                CREATE INDEX IF NOT EXISTS idx_files_user_id ON files(user_id);
                """
            )

            # Migration: Add folder_id to files if missing
            cursor = connection.execute("PRAGMA table_info(files)")
            columns = [row["name"] for row in cursor.fetchall()]
            if "folder_id" not in columns:
                connection.execute("ALTER TABLE files ADD COLUMN folder_id TEXT")
            
            # Ensure index exists after migration
            connection.execute("CREATE INDEX IF NOT EXISTS idx_files_folder_id ON files(folder_id)")

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def create_user(self, username: str, password_hash: str) -> UserRecord:
        created_at = _utc_now_timestamp()
        with self.connect() as connection:
            try:
                cursor = connection.execute(
                    """
                    INSERT INTO users (username, password_hash, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (username, password_hash, created_at),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Username already exists.") from exc

            user_id = int(cursor.lastrowid)

        return UserRecord(
            id=user_id,
            username=username,
            password_hash=password_hash,
            created_at=_timestamp_to_datetime(created_at),
        )

    def get_user_by_username(self, username: str) -> UserRecord | None:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT id, username, password_hash, created_at
                FROM users
                WHERE username = ?
                """,
                (username,),
            ).fetchone()

        if row is None:
            return None

        return UserRecord(
            id=int(row["id"]),
            username=row["username"],
            password_hash=row["password_hash"],
            created_at=_timestamp_to_datetime(int(row["created_at"])),
        )

    def create_session(self, token_hash: str, user_id: int, expires_at: int) -> None:
        created_at = _utc_now_timestamp()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO sessions (token_hash, user_id, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (token_hash, user_id, created_at, expires_at),
            )

    def get_user_for_token(self, token_hash: str) -> UserRecord | None:
        now = _utc_now_timestamp()
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT
                    u.id AS id,
                    u.username AS username,
                    u.password_hash AS password_hash,
                    u.created_at AS created_at,
                    s.expires_at AS expires_at
                FROM sessions AS s
                INNER JOIN users AS u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()

            if row is None:
                return None

            if int(row["expires_at"]) <= now:
                connection.execute(
                    "DELETE FROM sessions WHERE token_hash = ?",
                    (token_hash,),
                )
                return None

        return UserRecord(
            id=int(row["id"]),
            username=row["username"],
            password_hash=row["password_hash"],
            created_at=_timestamp_to_datetime(int(row["created_at"])),
        )

    def delete_session(self, token_hash: str) -> None:
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (token_hash,),
            )

    def create_folder(
        self,
        folder_id: str,
        user_id: int,
        parent_id: str | None,
        name: str,
    ) -> FolderRecord:
        created_at = _utc_now_timestamp()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO folders (id, user_id, parent_id, name, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (folder_id, user_id, parent_id, name, created_at),
            )

        return FolderRecord(
            id=folder_id,
            user_id=user_id,
            parent_id=parent_id,
            name=name,
            created_at=_timestamp_to_datetime(created_at),
        )

    def list_folders(self, user_id: int, parent_id: str | None) -> list[FolderRecord]:
        query = "SELECT id, user_id, parent_id, name, created_at FROM folders WHERE user_id = ? AND "
        params: list[any] = [user_id]
        if parent_id is None:
            query += "parent_id IS NULL"
        else:
            query += "parent_id = ?"
            params.append(parent_id)

        query += " ORDER BY name ASC"

        with self.connect() as connection:
            rows = connection.execute(query, params).fetchall()

        return [
            FolderRecord(
                id=row["id"],
                user_id=int(row["user_id"]),
                parent_id=row["parent_id"],
                name=row["name"],
                created_at=_timestamp_to_datetime(int(row["created_at"])),
            )
            for row in rows
        ]

    def get_folder(self, user_id: int, folder_id: str) -> FolderRecord | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id, user_id, parent_id, name, created_at FROM folders WHERE user_id = ? AND id = ?",
                (user_id, folder_id),
            ).fetchone()

        if row is None:
            return None

        return FolderRecord(
            id=row["id"],
            user_id=int(row["user_id"]),
            parent_id=row["parent_id"],
            name=row["name"],
            created_at=_timestamp_to_datetime(int(row["created_at"])),
        )

    def delete_folder(self, user_id: int, folder_id: str) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM folders WHERE user_id = ? AND id = ?",
                (user_id, folder_id),
            )
            return cursor.rowcount > 0

    def get_folder_by_name(self, user_id: int, parent_id: str | None, name: str) -> FolderRecord | None:
        query = "SELECT id, user_id, parent_id, name, created_at FROM folders WHERE user_id = ? AND name = ? AND "
        params = [user_id, name]
        if parent_id is None:
            query += "parent_id IS NULL"
        else:
            query += "parent_id = ?"
            params.append(parent_id)

        with self.connect() as connection:
            row = connection.execute(query, params).fetchone()

        if row is None:
            return None

        return FolderRecord(
            id=row["id"],
            user_id=int(row["user_id"]),
            parent_id=row["parent_id"],
            name=row["name"],
            created_at=_timestamp_to_datetime(int(row["created_at"])),
        )

    def get_file_by_name(self, user_id: int, folder_id: str | None, name: str) -> FileRecord | None:
        query = "SELECT id, user_id, folder_id, display_name, content_type, size_bytes, created_at FROM files WHERE user_id = ? AND display_name = ? AND "
        params = [user_id, name]
        if folder_id is None:
            query += "folder_id IS NULL"
        else:
            query += "folder_id = ?"
            params.append(folder_id)

        with self.connect() as connection:
            row = connection.execute(query, params).fetchone()

        if row is None:
            return None

        return FileRecord(
            id=row["id"],
            user_id=int(row["user_id"]),
            folder_id=row["folder_id"],
            display_name=row["display_name"],
            content_type=row["content_type"],
            size_bytes=int(row["size_bytes"]),
            created_at=_timestamp_to_datetime(int(row["created_at"])),
        )

    def create_file_record(
        self,
        file_id: str,
        user_id: int,
        folder_id: str | None,
        display_name: str,
        content_type: str,
        size_bytes: int,
    ) -> FileRecord:
        created_at = _utc_now_timestamp()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO files (id, user_id, folder_id, display_name, content_type, size_bytes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (file_id, user_id, folder_id, display_name, content_type, size_bytes, created_at),
            )

        return FileRecord(
            id=file_id,
            user_id=user_id,
            folder_id=folder_id,
            display_name=display_name,
            content_type=content_type,
            size_bytes=size_bytes,
            created_at=_timestamp_to_datetime(created_at),
        )

    def list_files(self, user_id: int, folder_id: str | None = None) -> list[FileRecord]:
        query = "SELECT id, user_id, folder_id, display_name, content_type, size_bytes, created_at FROM files WHERE user_id = ? AND "
        params: list[any] = [user_id]
        if folder_id is None:
            query += "folder_id IS NULL"
        else:
            query += "folder_id = ?"
            params.append(folder_id)

        query += " ORDER BY created_at DESC, id DESC"

        with self.connect() as connection:
            rows = connection.execute(query, params).fetchall()

        return [
            FileRecord(
                id=row["id"],
                user_id=int(row["user_id"]),
                folder_id=row["folder_id"],
                display_name=row["display_name"],
                content_type=row["content_type"],
                size_bytes=int(row["size_bytes"]),
                created_at=_timestamp_to_datetime(int(row["created_at"])),
            )
            for row in rows
        ]

    def get_file_record(self, user_id: int, file_id: str) -> FileRecord | None:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT id, user_id, folder_id, display_name, content_type, size_bytes, created_at
                FROM files
                WHERE user_id = ? AND id = ?
                """,
                (user_id, file_id),
            ).fetchone()

        if row is None:
            return None

        return FileRecord(
            id=row["id"],
            user_id=int(row["user_id"]),
            folder_id=row["folder_id"],
            display_name=row["display_name"],
            content_type=row["content_type"],
            size_bytes=int(row["size_bytes"]),
            created_at=_timestamp_to_datetime(int(row["created_at"])),
        )

    def delete_file_record(self, user_id: int, file_id: str) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM files WHERE user_id = ? AND id = ?",
                (user_id, file_id),
            )
            return cursor.rowcount > 0