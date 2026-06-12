"""Tag API tests."""

import io
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient


async def register_and_login(client: AsyncClient, email: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0]},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    response = await client.post(
        "/api/v1/workspaces",
        json={"name": "Tag Workspace", "type": "personal"},
        headers=headers,
    )
    return response.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, workspace_id: str) -> str:
    response = await client.post(
        "/api/v1/folders",
        json={"name": "Tag Folder", "workspace_id": workspace_id},
        headers=headers,
    )
    return response.json()["id"]


class MockMinIOClient:
    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        Body.read()
        return MagicMock()


@pytest.fixture
def mock_minio(monkeypatch):
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: MockMinIOClient())
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")


@pytest.mark.asyncio
async def test_file_tags_can_be_added_listed_and_removed(client: AsyncClient, mock_minio):
    headers = await register_and_login(client, "tags@test.com")
    workspace_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, workspace_id)
    upload_resp = await client.post(
        "/api/v1/files/upload",
        files={"file": ("tagged.txt", io.BytesIO(b"body"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_resp.json()["id"]

    add_resp = await client.post(
        f"/api/v1/tags/files/{file_id}",
        json={"file_id": file_id, "tag_name": "Finance"},
        headers=headers,
    )
    tag = add_resp.json()[0]
    list_resp = await client.get(f"/api/v1/tags/files/{file_id}", headers=headers)
    remove_resp = await client.delete(f"/api/v1/tags/files/{file_id}/{tag['id']}", headers=headers)
    after_remove_resp = await client.get(f"/api/v1/tags/files/{file_id}", headers=headers)

    assert add_resp.status_code == 200
    assert list_resp.status_code == 200
    assert list_resp.json()[0]["name"] == "Finance"
    assert remove_resp.status_code == 200
    assert after_remove_resp.json() == []
