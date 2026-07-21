"""Resumable upload API tests."""

import io
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient


async def get_auth_headers(client: AsyncClient, email: str, password: str = "password123") -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Test User"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def create_workspace(client: AsyncClient, headers: dict, name: str = "Test Workspace") -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": name, "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, ws_id: str, name: str = "Uploads") -> str:
    resp = await client.post(
        "/api/v1/folders",
        json={"name": name, "workspace_id": ws_id},
        headers=headers,
    )
    return resp.json()["id"]


class MockMinIOClient:
    def __init__(self):
        self._storage: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        self._storage[Key] = Body.read()
        return MagicMock()

    def get_object(self, Bucket, Key):
        data = self._storage.get(Key, b"")
        return {"Body": io.BytesIO(data)}

    def delete_object(self, Bucket, Key):
        self._storage.pop(Key, None)
        return MagicMock()


@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.uploads.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.uploads.get_bucket", lambda: "docuvault")
    return mock_client


@pytest.mark.asyncio
async def test_create_upload_session_and_resume_state(client: AsyncClient, mock_minio):
    """Upload sessions record uploaded chunks for resumable clients."""
    headers = await get_auth_headers(client, "chunk-resume@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    create_response = await client.post(
        "/api/v1/uploads/sessions",
        json={
            "file_name": "large.txt",
            "mime_type": "text/plain",
            "size_bytes": 11,
            "folder_id": folder_id,
            "total_chunks": 2,
            "chunk_size": 6,
        },
        headers=headers,
    )
    assert create_response.status_code == 201, create_response.text
    session = create_response.json()
    assert session["status"] == "active"
    assert session["uploaded_chunks"] == []

    chunk_response = await client.post(
        f"/api/v1/uploads/sessions/{session['id']}/chunks/0",
        files={"chunk": ("chunk-0", io.BytesIO(b"hello "), "application/octet-stream")},
        headers=headers,
    )
    assert chunk_response.status_code == 200
    assert chunk_response.json()["uploaded_chunks"] == [0]

    resume_response = await client.get(
        f"/api/v1/uploads/sessions/{session['id']}",
        headers=headers,
    )
    assert resume_response.status_code == 200
    assert resume_response.json()["uploaded_chunks"] == [0]


@pytest.mark.asyncio
async def test_create_upload_session_rejects_unbounded_or_inconsistent_geometry(client: AsyncClient, mock_minio):
    headers = await get_auth_headers(client, "chunk-geometry@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    excessive = await client.post(
        "/api/v1/uploads/sessions",
        json={
            "file_name": "hostile.bin",
            "size_bytes": 1,
            "folder_id": folder_id,
            "total_chunks": 1_000_000_000,
            "chunk_size": 1,
        },
        headers=headers,
    )
    inconsistent = await client.post(
        "/api/v1/uploads/sessions",
        json={
            "file_name": "inconsistent.bin",
            "size_bytes": 10,
            "folder_id": folder_id,
            "total_chunks": 2,
            "chunk_size": 2,
        },
        headers=headers,
    )

    assert excessive.status_code == 422
    assert inconsistent.status_code == 422


@pytest.mark.asyncio
async def test_complete_upload_rejects_missing_chunks(client: AsyncClient, mock_minio):
    """Completion is rejected until all declared chunks have been uploaded."""
    headers = await get_auth_headers(client, "chunk-missing@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    create_response = await client.post(
        "/api/v1/uploads/sessions",
        json={
            "file_name": "partial.txt",
            "mime_type": "text/plain",
            "size_bytes": 12,
            "folder_id": folder_id,
            "total_chunks": 2,
            "chunk_size": 6,
        },
        headers=headers,
    )
    session_id = create_response.json()["id"]
    await client.post(
        f"/api/v1/uploads/sessions/{session_id}/chunks/0",
        files={"chunk": ("chunk-0", io.BytesIO(b"first "), "application/octet-stream")},
        headers=headers,
    )

    complete_response = await client.post(
        f"/api/v1/uploads/sessions/{session_id}/complete",
        headers=headers,
    )
    assert complete_response.status_code == 409
    assert "missing" in complete_response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_complete_upload_assembles_file_record(client: AsyncClient, mock_minio):
    """Completing a full chunk set assembles storage and creates a file record."""
    headers = await get_auth_headers(client, "chunk-complete@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    create_response = await client.post(
        "/api/v1/uploads/sessions",
        json={
            "file_name": "assembled.txt",
            "mime_type": "text/plain",
            "size_bytes": 11,
            "folder_id": folder_id,
            "total_chunks": 2,
            "chunk_size": 6,
        },
        headers=headers,
    )
    session_id = create_response.json()["id"]
    await client.post(
        f"/api/v1/uploads/sessions/{session_id}/chunks/0",
        files={"chunk": ("chunk-0", io.BytesIO(b"hello "), "application/octet-stream")},
        headers=headers,
    )
    await client.post(
        f"/api/v1/uploads/sessions/{session_id}/chunks/1",
        files={"chunk": ("chunk-1", io.BytesIO(b"world"), "application/octet-stream")},
        headers=headers,
    )

    complete_response = await client.post(
        f"/api/v1/uploads/sessions/{session_id}/complete",
        headers=headers,
    )
    assert complete_response.status_code == 201, complete_response.text
    data = complete_response.json()
    assert data["file"]["name"] == "assembled.txt"
    assert data["file"]["folder_id"] == folder_id
    assert data["file"]["size_bytes"] == 11
    assert data["session"]["status"] == "completed"

    stored = b"".join(mock_minio._storage.values())
    assert b"hello world" in stored


@pytest.mark.asyncio
async def test_chunk_size_must_match_declared_geometry(client: AsyncClient, mock_minio):
    headers = await get_auth_headers(client, "chunk-exact-size@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    created = await client.post(
        "/api/v1/uploads/sessions",
        json={"file_name": "one.bin", "size_bytes": 1, "folder_id": folder_id, "total_chunks": 1, "chunk_size": 100},
        headers=headers,
    )

    response = await client.post(
        f"/api/v1/uploads/sessions/{created.json()['id']}/chunks/0",
        files={"chunk": ("chunk", io.BytesIO(b"X" * 100), "application/octet-stream")},
        headers=headers,
    )

    assert response.status_code == 413
