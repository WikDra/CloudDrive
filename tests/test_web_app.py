from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.web.main import create_app


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_web_file_lifecycle(tmp_path: Path) -> None:
    app = create_app(tmp_path / "cloud-vault-data")
    client = TestClient(app)

    register_response = client.post(
        "/api/v1/auth/register",
        json={"username": "Alice", "password": "Secret1234"},
    )
    assert register_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        json={"username": "Alice", "password": "Secret1234"},
    )
    assert login_response.status_code == 200

    token = login_response.json()["access_token"]
    headers = _auth_headers(token)

    upload_response = client.post(
        "/api/v1/files?display_name=encrypted-report.vault",
        content=b"encrypted-payload",
        headers=headers,
    )
    assert upload_response.status_code == 201

    file_id = upload_response.json()["id"]

    me_response = client.get("/api/v1/me", headers=headers)
    assert me_response.status_code == 200
    assert me_response.json()["username"] == "alice"

    list_response = client.get("/api/v1/files", headers=headers)
    assert list_response.status_code == 200
    assert list_response.json()[0]["display_name"] == "encrypted-report.vault"

    meta_response = client.get(f"/api/v1/files/{file_id}", headers=headers)
    assert meta_response.status_code == 200
    assert meta_response.json()["download_url"] == f"/api/v1/files/{file_id}/download"

    download_response = client.get(f"/api/v1/files/{file_id}/download", headers=headers)
    assert download_response.status_code == 200
    assert download_response.content == b"encrypted-payload"

    delete_response = client.delete(f"/api/v1/files/{file_id}", headers=headers)
    assert delete_response.status_code == 204

    assert client.get("/api/v1/files", headers=headers).json() == []


def test_rejects_unauthenticated_requests(tmp_path: Path) -> None:
    app = create_app(tmp_path / "cloud-vault-data")
    client = TestClient(app)

    response = client.get("/api/v1/files")
    assert response.status_code == 401


def test_custom_data_dir_is_used(tmp_path: Path) -> None:
    data_dir = tmp_path / "custom-root"
    app = create_app(data_dir)

    context = app.state.context

    assert context.settings.data_dir == data_dir
    assert context.settings.database_path == data_dir / "cloud_vault.sqlite3"
    assert context.settings.blobs_dir == data_dir / "blobs"


def test_root_serves_frontend(tmp_path: Path) -> None:
    app = create_app(tmp_path / "cloud-vault-data")
    client = TestClient(app)

    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Cloud Vault" in response.text


def test_assets_are_served(tmp_path: Path) -> None:
    app = create_app(tmp_path / "cloud-vault-data")
    client = TestClient(app)

    response = client.get("/assets/app.js")

    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]


def test_password_hash_round_trip() -> None:
    from app.web.security import hash_password, verify_password

    encoded = hash_password("Secret1234")

    assert verify_password("Secret1234", encoded)
    assert not verify_password("Wrong1234", encoded)