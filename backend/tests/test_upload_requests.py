"""Upload request link API tests."""

import io
from datetime import datetime, timedelta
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
        params={"email": email, "password": password},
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


async def create_folder(client: AsyncClient, headers: dict, ws_id: str, name: str = "Requests") -> str:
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


@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.upload_requests.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.upload_requests.get_bucket", lambda: "docuvault")
    return mock_client


@pytest.mark.asyncio
async def test_create_upload_request_and_anonymous_upload(client: AsyncClient, mock_minio):
    """Managers can create an upload link and anonymous users can upload through it."""
    headers = await get_auth_headers(client, "request-create@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    create_response = await client.post(
        "/api/v1/upload-requests",
        json={
            "folder_id": folder_id,
            "title": "Vendor Files",
            "expires_at": (datetime.utcnow() + timedelta(hours=1)).isoformat(),
            "max_uses": 2,
        },
        headers=headers,
    )
    assert create_response.status_code == 201, create_response.text
    request_data = create_response.json()
    assert request_data["title"] == "Vendor Files"
    assert request_data["token"]
    assert request_data["upload_url"].endswith(request_data["token"])

    public_response = await client.get(f"/api/v1/upload-requests/public/{request_data['token']}")
    assert public_response.status_code == 200
    assert public_response.json()["title"] == "Vendor Files"

    upload_response = await client.post(
        f"/api/v1/upload-requests/public/{request_data['token']}/upload",
        files={"file": ("vendor.txt", io.BytesIO(b"vendor data"), "text/plain")},
    )
    assert upload_response.status_code == 201, upload_response.text
    assert upload_response.json()["name"] == "vendor.txt"
    assert upload_response.json()["folder_id"] == folder_id


@pytest.mark.asyncio
async def test_upload_request_enforces_max_uses(client: AsyncClient, mock_minio):
    """Upload links stop accepting files after max_uses is reached."""
    headers = await get_auth_headers(client, "request-max@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    create_response = await client.post(
        "/api/v1/upload-requests",
        json={"folder_id": folder_id, "max_uses": 1},
        headers=headers,
    )
    token = create_response.json()["token"]

    first = await client.post(
        f"/api/v1/upload-requests/public/{token}/upload",
        files={"file": ("first.txt", io.BytesIO(b"first"), "text/plain")},
    )
    assert first.status_code == 201

    second = await client.post(
        f"/api/v1/upload-requests/public/{token}/upload",
        files={"file": ("second.txt", io.BytesIO(b"second"), "text/plain")},
    )
    assert second.status_code == 410
    assert "maximum" in second.json()["detail"].lower()


@pytest.mark.asyncio
async def test_upload_request_can_be_disabled(client: AsyncClient, mock_minio):
    """Disabled upload links reject anonymous uploads."""
    headers = await get_auth_headers(client, "request-disable@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    create_response = await client.post(
        "/api/v1/upload-requests",
        json={"folder_id": folder_id, "title": "Disable Me"},
        headers=headers,
    )
    request_data = create_response.json()

    disable_response = await client.delete(
        f"/api/v1/upload-requests/{request_data['id']}",
        headers=headers,
    )
    assert disable_response.status_code == 200
    assert disable_response.json()["is_active"] is False

    upload_response = await client.post(
        f"/api/v1/upload-requests/public/{request_data['token']}/upload",
        files={"file": ("blocked.txt", io.BytesIO(b"blocked"), "text/plain")},
    )
    assert upload_response.status_code == 410
    assert "disabled" in upload_response.json()["detail"].lower()

