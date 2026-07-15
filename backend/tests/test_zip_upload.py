"""ZIP upload handling tests."""

import io
import zipfile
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
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": "ZIP Workspace", "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, ws_id: str) -> str:
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "ZIP Target", "workspace_id": ws_id},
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
        obj = MagicMock()
        obj.read.return_value = data
        obj.read_chunk = lambda size: [data[i:i+size] for i in range(0, len(data), size)]
        obj.close = MagicMock()
        return obj


@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return mock_client


def build_zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_zip_upload_can_be_kept_as_single_file(client: AsyncClient, mock_minio):
    """Default ZIP upload stores the ZIP as a normal file."""
    headers = await get_auth_headers(client, "zip-keep@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    zip_bytes = build_zip({"inside.txt": b"inside"})

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("archive.zip", io.BytesIO(zip_bytes), "application/zip")},
        data={"folder_id": folder_id},
        headers=headers,
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["name"] == "archive.zip"
    assert data["mime_type"] == "application/zip"


@pytest.mark.asyncio
async def test_zip_upload_extracts_folder_hierarchy(client: AsyncClient, mock_minio):
    """Extract mode creates folders and uploads ZIP entries as normal files."""
    headers = await get_auth_headers(client, "zip-extract@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    zip_bytes = build_zip({
        "docs/readme.txt": b"readme",
        "docs/specs/spec.txt": b"spec",
        "root.txt": b"root",
    })

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("archive.zip", io.BytesIO(zip_bytes), "application/zip")},
        data={"folder_id": folder_id, "zip_mode": "extract"},
        headers=headers,
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["extracted"] is True
    assert data["root_folder"]["name"] == "archive"
    assert {item["name"] for item in data["files"]} == {"readme.txt", "spec.txt", "root.txt"}

    root_contents = await client.get(
        f"/api/v1/folders/{folder_id}/contents",
        headers=headers,
    )
    names = {item["name"] for item in root_contents.json()["items"]}
    assert "archive" in names


@pytest.mark.asyncio
async def test_zip_upload_rejects_path_traversal(client: AsyncClient, mock_minio):
    """ZIP extraction rejects entries that escape the target folder."""
    headers = await get_auth_headers(client, "zip-traversal@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    zip_bytes = build_zip({"../evil.txt": b"evil"})

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("evil.zip", io.BytesIO(zip_bytes), "application/zip")},
        data={"folder_id": folder_id, "zip_mode": "extract"},
        headers=headers,
    )

    assert response.status_code == 400
    assert "unsafe" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_zip_upload_rejects_blocked_extracted_file_type(client: AsyncClient, mock_minio):
    headers = await get_auth_headers(client, "zip-blocked-type@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    zip_bytes = build_zip({"payload.exe": b"MZ harmless fixture"})

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("blocked.zip", io.BytesIO(zip_bytes), "application/zip")},
        data={"folder_id": folder_id, "zip_mode": "extract"},
        headers=headers,
    )

    assert response.status_code == 415
