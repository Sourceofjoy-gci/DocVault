"""Lifecycle state and version retention tests."""

import io
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient


async def get_auth_headers(client: AsyncClient, email: str, password: str = "password123") -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Lifecycle User"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": "Lifecycle Workspace", "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, ws_id: str) -> str:
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Lifecycle Folder", "workspace_id": ws_id},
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
        obj.close = MagicMock()
        return obj


@pytest.fixture
def mock_minio(monkeypatch):
    client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return client


async def upload_file(client: AsyncClient, headers: dict, folder_id: str) -> str:
    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("life.txt", io.BytesIO(b"v1"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    return response.json()["id"]


@pytest.mark.asyncio
async def test_lifecycle_state_transition_and_permission(client: AsyncClient, mock_minio):
    owner_headers = await get_auth_headers(client, "lifecycle-owner@test.com")
    outsider_headers = await get_auth_headers(client, "lifecycle-outsider@test.com")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    file_id = await upload_file(client, owner_headers, folder_id)

    current = await client.get(f"/api/v1/lifecycle/files/{file_id}", headers=owner_headers)
    assert current.status_code == 200
    assert current.json()["lifecycle_state"] == "active"

    updated = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/state",
        json={"state": "archived"},
        headers=owner_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["lifecycle_state"] == "archived"

    denied = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/state",
        json={"state": "active"},
        headers=outsider_headers,
    )
    assert denied.status_code == 404


@pytest.mark.asyncio
async def test_invalid_lifecycle_transition_rejected(client: AsyncClient, mock_minio):
    headers = await get_auth_headers(client, "lifecycle-invalid@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    file_id = await upload_file(client, headers, folder_id)

    response = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/state",
        json={"state": "disposed"},
        headers=headers,
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_version_retention_prunes_old_versions(client: AsyncClient, mock_minio):
    headers = await get_auth_headers(client, "lifecycle-retention@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    file_id = await upload_file(client, headers, folder_id)
    for version in range(2, 5):
        response = await client.post(
            f"/api/v1/files/{file_id}/versions",
            files={"file": ("life.txt", io.BytesIO(f"v{version}".encode()), "text/plain")},
            data={"change_note": f"v{version}"},
            headers=headers,
        )
        assert response.status_code == 201

    policy = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/retention",
        json={"version_retention_count": 2},
        headers=headers,
    )
    assert policy.status_code == 200
    assert policy.json()["version_retention_count"] == 2

    pruned = await client.post(f"/api/v1/lifecycle/files/{file_id}/prune-versions", headers=headers)
    assert pruned.status_code == 200
    assert pruned.json()["pruned_count"] == 2

    versions = (await client.get(f"/api/v1/files/{file_id}/versions", headers=headers)).json()
    assert [version["version_number"] for version in versions] == [3, 4]
    assert versions[-1]["is_current"] is True


@pytest.mark.asyncio
async def test_active_legal_hold_blocks_lifecycle_disposal(client: AsyncClient, mock_minio):
    headers = await get_auth_headers(client, "lifecycle-held-disposal@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    file_id = await upload_file(client, headers, folder_id)
    archived = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/state",
        json={"state": "archived"},
        headers=headers,
    )
    assert archived.status_code == 200
    hold = await client.post(
        "/api/v1/governance/legal-holds",
        json={"file_id": file_id, "reason": "Preserve for litigation"},
        headers=headers,
    )
    assert hold.status_code == 201

    response = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/state",
        json={"state": "disposed"},
        headers=headers,
    )

    assert response.status_code == 409
    lifecycle = await client.get(f"/api/v1/lifecycle/files/{file_id}", headers=headers)
    assert lifecycle.status_code == 200
    assert lifecycle.json()["lifecycle_state"] == "archived"


@pytest.mark.asyncio
async def test_active_legal_hold_blocks_version_pruning(client: AsyncClient, mock_minio):
    headers = await get_auth_headers(client, "lifecycle-held-pruning@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    file_id = await upload_file(client, headers, folder_id)
    for version in range(2, 4):
        created = await client.post(
            f"/api/v1/files/{file_id}/versions",
            files={"file": ("life.txt", io.BytesIO(f"v{version}".encode()), "text/plain")},
            data={"change_note": f"v{version}"},
            headers=headers,
        )
        assert created.status_code == 201
    policy = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/retention",
        json={"version_retention_count": 1},
        headers=headers,
    )
    assert policy.status_code == 200
    hold = await client.post(
        "/api/v1/governance/legal-holds",
        json={"file_id": file_id, "reason": "Preserve every version"},
        headers=headers,
    )
    assert hold.status_code == 201

    response = await client.post(
        f"/api/v1/lifecycle/files/{file_id}/prune-versions", headers=headers
    )

    assert response.status_code == 409
    versions = await client.get(f"/api/v1/files/{file_id}/versions", headers=headers)
    assert len(versions.json()) == 3
