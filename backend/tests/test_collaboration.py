"""Collaboration, activity, comments, and notification tests."""

import io
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient


async def register_and_login(client: AsyncClient, email: str) -> tuple[dict, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0]},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    return headers, me.json()["id"]


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": "Collab Workspace", "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, ws_id: str) -> str:
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Collab Folder", "workspace_id": ws_id},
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
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return mock_client


async def upload_file(client: AsyncClient, headers: dict, folder_id: str) -> str:
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("collab.txt", io.BytesIO(b"collab"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    return upload.json()["id"]


@pytest.mark.asyncio
async def test_comment_mentions_create_notification(client: AsyncClient, mock_minio):
    owner_headers, _owner_id = await register_and_login(client, "comment-owner@test.com")
    recipient_headers, recipient_id = await register_and_login(client, "comment-recipient@test.com")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    file_id = await upload_file(client, owner_headers, folder_id)

    response = await client.post(
        f"/api/v1/comments/files/{file_id}",
        json={"body": "Please review @comment-recipient@test.com"},
        headers=owner_headers,
    )

    assert response.status_code == 201, response.text
    notifications = await client.get("/api/v1/notifications", headers=recipient_headers)
    assert notifications.status_code == 200
    data = notifications.json()
    assert len(data) == 1
    assert data[0]["user_id"] == recipient_id
    assert data[0]["is_read"] is False
    assert data[0]["resource_id"] == file_id


@pytest.mark.asyncio
async def test_notification_read_state(client: AsyncClient, mock_minio):
    owner_headers, _owner_id = await register_and_login(client, "read-owner@test.com")
    recipient_headers, _recipient_id = await register_and_login(client, "read-recipient@test.com")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    file_id = await upload_file(client, owner_headers, folder_id)
    await client.post(
        f"/api/v1/comments/files/{file_id}",
        json={"body": "Ping @read-recipient@test.com"},
        headers=owner_headers,
    )
    notification = (await client.get("/api/v1/notifications", headers=recipient_headers)).json()[0]

    response = await client.patch(f"/api/v1/notifications/{notification['id']}/read", headers=recipient_headers)

    assert response.status_code == 200
    assert response.json()["is_read"] is True


@pytest.mark.asyncio
async def test_activity_requires_file_access(client: AsyncClient, mock_minio):
    owner_headers, _owner_id = await register_and_login(client, "activity-owner@test.com")
    outsider_headers, _outsider_id = await register_and_login(client, "activity-outsider@test.com")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    file_id = await upload_file(client, owner_headers, folder_id)
    await client.post(
        f"/api/v1/comments/files/{file_id}",
        json={"body": "Visible activity"},
        headers=owner_headers,
    )

    allowed = await client.get(f"/api/v1/activity/files/{file_id}", headers=owner_headers)
    denied = await client.get(f"/api/v1/activity/files/{file_id}", headers=outsider_headers)

    assert allowed.status_code == 200
    assert any(item["type"] == "comment" for item in allowed.json())
    assert denied.status_code == 404
