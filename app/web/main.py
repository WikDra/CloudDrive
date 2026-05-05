from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
from pathlib import Path
from typing import Final
from urllib.parse import quote
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import FileResponse as StarletteFileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.web.database import AppDatabase, FileRecord, UserRecord
from app.web.security import digest_token, generate_token, hash_password, verify_password
from app.web.settings import WebAppSettings
from app.web.storage import LocalBlobStorage

DEFAULT_CONTENT_TYPE: Final[str] = "application/octet-stream"
USERNAME_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[a-z0-9_.-]+$")
STATIC_DIR: Final[Path] = Path(__file__).resolve().parent / "static"
INDEX_HTML: Final[Path] = STATIC_DIR / "index.html"

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class WebContext:
    settings: WebAppSettings
    database: AppDatabase
    storage: LocalBlobStorage


class AuthRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)


class AuthUserResponse(BaseModel):
    id: int
    username: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: AuthUserResponse


class FileResponse(BaseModel):
    id: str
    folder_id: str | None
    display_name: str
    content_type: str
    size_bytes: int
    created_at: datetime
    download_url: str


class FolderResponse(BaseModel):
    id: str
    parent_id: str | None
    name: str
    created_at: datetime


class FolderCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: str | None = None


def _now_utc() -> datetime:
    return datetime.now(tz=timezone.utc)


def _epoch_now() -> int:
    return int(_now_utc().timestamp())


def _normalize_username(username: str) -> str:
    normalized = username.strip().lower()
    if not normalized or not USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError(
            "Username may contain only letters, digits, underscores, dots, and hyphens."
        )
    return normalized


def _normalize_display_name(display_name: str) -> str:
    normalized = display_name.strip()
    if not normalized:
        raise ValueError("Display name cannot be empty.")
    return normalized


def _user_to_response(user: UserRecord) -> AuthUserResponse:
    return AuthUserResponse(id=user.id, username=user.username)


def _file_to_response(file_record: FileRecord) -> FileResponse:
    return FileResponse(
        id=file_record.id,
        folder_id=file_record.folder_id,
        display_name=file_record.display_name,
        content_type=file_record.content_type,
        size_bytes=file_record.size_bytes,
        created_at=file_record.created_at,
        download_url=f"/api/v1/files/{file_record.id}/download",
    )


def _folder_to_response(folder_record: FolderRecord) -> FolderResponse:
    return FolderResponse(
        id=folder_record.id,
        parent_id=folder_record.parent_id,
        name=folder_record.name,
        created_at=folder_record.created_at,
    )


def _get_context(request: Request) -> WebContext:
    return request.app.state.context


def _issue_auth_response(context: WebContext, user: UserRecord) -> AuthResponse:
    token = generate_token()
    token_hash = digest_token(token)
    expires_at = _epoch_now() + context.settings.session_ttl_seconds
    context.database.create_session(token_hash, user.id, expires_at)
    return AuthResponse(
        access_token=token,
        expires_at=datetime.fromtimestamp(expires_at, tz=timezone.utc),
        user=_user_to_response(user),
    )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> UserRecord:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    context = _get_context(request)
    user = context.database.get_user_for_token(digest_token(credentials.credentials))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
        )

    return user


def create_app(data_dir: Path | None = None) -> FastAPI:
    settings = WebAppSettings.from_data_dir(data_dir)
    database = AppDatabase(settings.database_path)
    storage = LocalBlobStorage(settings.blobs_dir)

    database.initialize()
    storage.initialize()

    app = FastAPI(title="Cloud Vault", version="0.1.0")
    app.state.context = WebContext(
        settings=settings,
        database=database,
        storage=storage,
    )

    app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/", include_in_schema=False)
    def root() -> StarletteFileResponse:
        return StarletteFileResponse(INDEX_HTML)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/v1/auth/register", response_model=AuthResponse, status_code=201)
    def register(request: Request, payload: AuthRequest) -> AuthResponse:
        context = _get_context(request)

        try:
            username = _normalize_username(payload.username)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        if context.database.get_user_by_username(username) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already exists.",
            )

        password_hash = hash_password(payload.password)
        user = context.database.create_user(username, password_hash)
        return _issue_auth_response(context, user)

    @app.post("/api/v1/auth/login", response_model=AuthResponse)
    def login(request: Request, payload: AuthRequest) -> AuthResponse:
        context = _get_context(request)

        try:
            username = _normalize_username(payload.username)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        user = context.database.get_user_by_username(username)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password.",
            )

        return _issue_auth_response(context, user)

    @app.post("/api/v1/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
    def logout(
        request: Request,
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    ) -> Response:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing bearer token.",
            )

        context = _get_context(request)
        context.database.delete_session(digest_token(credentials.credentials))
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/api/v1/me", response_model=AuthUserResponse)
    def me(current_user: UserRecord = Depends(get_current_user)) -> AuthUserResponse:
        return _user_to_response(current_user)

    @app.get("/api/v1/folders", response_model=list[FolderResponse])
    def list_folders(
        request: Request,
        parent_id: str | None = Query(default=None),
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[FolderResponse]:
        context = _get_context(request)
        return [_folder_to_response(f) for f in context.database.list_folders(current_user.id, parent_id)]

    @app.post("/api/v1/folders", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
    def create_folder(
        request: Request,
        payload: FolderCreateRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> FolderResponse:
        context = _get_context(request)
        folder_id = uuid4().hex
        
        if payload.parent_id:
            parent = context.database.get_folder(current_user.id, payload.parent_id)
            if parent is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent folder not found.")

        # Check for duplicate folder name
        existing = context.database.get_folder_by_name(current_user.id, payload.parent_id, payload.name)
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A folder with this name already exists.")

        folder = context.database.create_folder(
            folder_id=folder_id,
            user_id=current_user.id,
            parent_id=payload.parent_id,
            name=payload.name,
        )
        return _folder_to_response(folder)

    @app.get("/api/v1/folders/{folder_id}", response_model=FolderResponse)
    def get_folder(
        folder_id: str,
        request: Request,
        current_user: UserRecord = Depends(get_current_user),
    ) -> FolderResponse:
        context = _get_context(request)
        folder = context.database.get_folder(current_user.id, folder_id)
        if folder is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found.")
        return _folder_to_response(folder)

    @app.delete("/api/v1/folders/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_folder(
        folder_id: str,
        request: Request,
        current_user: UserRecord = Depends(get_current_user),
    ) -> Response:
        context = _get_context(request)
        success = context.database.delete_folder(current_user.id, folder_id)
        if not success:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found.")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/api/v1/files", response_model=list[FileResponse])
    def list_files(
        request: Request,
        folder_id: str | None = Query(default=None),
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[FileResponse]:
        context = _get_context(request)
        return [_file_to_response(file_record) for file_record in context.database.list_files(current_user.id, folder_id)]

    @app.post("/api/v1/files", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
    async def upload_file(
        request: Request,
        display_name: str = Query(min_length=1, max_length=255),
        content_type: str | None = Query(default=None, max_length=255),
        folder_id: str | None = Query(default=None),
        current_user: UserRecord = Depends(get_current_user),
    ) -> FileResponse:
        context = _get_context(request)
        payload = await request.body()
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file payload cannot be empty.",
            )

        try:
            normalized_display_name = _normalize_display_name(display_name)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        if folder_id:
            folder = context.database.get_folder(current_user.id, folder_id)
            if folder is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found.")

        # Check for duplicate file name
        existing = context.database.get_file_by_name(current_user.id, folder_id, normalized_display_name)
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A file with this name already exists.")

        file_id = uuid4().hex
        resolved_content_type = content_type or request.headers.get("content-type") or DEFAULT_CONTENT_TYPE
        context.storage.save(current_user.id, file_id, payload)
        file_record = context.database.create_file_record(
            file_id=file_id,
            user_id=current_user.id,
            folder_id=folder_id,
            display_name=normalized_display_name,
            content_type=resolved_content_type,
            size_bytes=len(payload),
        )
        return _file_to_response(file_record)

    @app.get("/api/v1/files/{file_id}", response_model=FileResponse)
    def get_file(
        file_id: str,
        request: Request,
        current_user: UserRecord = Depends(get_current_user),
    ) -> FileResponse:
        context = _get_context(request)
        file_record = context.database.get_file_record(current_user.id, file_id)
        if file_record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
        return _file_to_response(file_record)

    @app.get("/api/v1/files/{file_id}/download")
    def download_file(
        file_id: str,
        request: Request,
        current_user: UserRecord = Depends(get_current_user),
    ) -> Response:
        context = _get_context(request)
        file_record = context.database.get_file_record(current_user.id, file_id)
        if file_record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")

        try:
            payload = context.storage.read(current_user.id, file_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File payload is missing.") from exc

        headers = {
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(file_record.display_name)}",
        }
        return Response(content=payload, media_type=file_record.content_type, headers=headers)

    @app.delete("/api/v1/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_file(
        file_id: str,
        request: Request,
        current_user: UserRecord = Depends(get_current_user),
    ) -> Response:
        context = _get_context(request)
        file_record = context.database.get_file_record(current_user.id, file_id)
        if file_record is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")

        context.storage.delete(current_user.id, file_id)
        context.database.delete_file_record(current_user.id, file_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.web.main:app", host="0.0.0.0", port=8000, reload=False)