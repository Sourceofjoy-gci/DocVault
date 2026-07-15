"""Governance API tests."""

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
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    response = await client.post(
        "/api/v1/workspaces",
        json={"name": "Governance Workspace", "type": "personal"},
        headers=headers,
    )
    return response.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, workspace_id: str) -> str:
    response = await client.post(
        "/api/v1/folders",
        json={"name": "Governance Folder", "workspace_id": workspace_id},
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
async def test_retention_category_crud(client: AsyncClient):
    headers = await register_and_login(client, "governance-retention@test.com")
    workspace_id = await create_workspace(client, headers)

    create_resp = await client.post(
        "/api/v1/governance/retention",
        json={
            "name": "Seven Year Records",
            "retention_days": 2555,
            "disposal_action": "review",
            "workspace_id": workspace_id,
        },
        headers=headers,
    )
    category_id = create_resp.json()["id"]
    update_resp = await client.patch(
        f"/api/v1/governance/retention/{category_id}",
        json={"name": "Seven Year Finance", "retention_days": 2600, "disposal_action": "archive"},
        headers=headers,
    )
    list_resp = await client.get(
        "/api/v1/governance/retention",
        params={"workspace_id": workspace_id},
        headers=headers,
    )
    delete_resp = await client.delete(f"/api/v1/governance/retention/{category_id}", headers=headers)

    assert create_resp.status_code == 201
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "Seven Year Finance"
    assert update_resp.json()["retention_days"] == 2600
    assert list_resp.status_code == 200
    assert [category["id"] for category in list_resp.json()] == [category_id]
    assert delete_resp.status_code == 200


@pytest.mark.asyncio
async def test_legal_hold_blocks_delete_until_released(client: AsyncClient, mock_minio):
    headers = await register_and_login(client, "governance-hold@test.com")
    workspace_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, workspace_id)
    upload_resp = await client.post(
        "/api/v1/files/upload",
        files={"file": ("held.txt", io.BytesIO(b"hold"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_resp.json()["id"]

    hold_resp = await client.post(
        "/api/v1/governance/legal-holds",
        json={"file_id": file_id, "reason": "Litigation"},
        headers=headers,
    )
    hold_id = hold_resp.json()["id"]
    blocked_delete_resp = await client.delete(f"/api/v1/files/{file_id}", headers=headers)
    release_resp = await client.delete(f"/api/v1/governance/legal-holds/{hold_id}", headers=headers)
    delete_resp = await client.delete(f"/api/v1/files/{file_id}", headers=headers)

    assert hold_resp.status_code == 201
    assert blocked_delete_resp.status_code == 409
    assert release_resp.status_code == 200
    assert delete_resp.status_code == 200


@pytest.mark.asyncio
async def test_retention_categories_are_isolated_by_workspace(client: AsyncClient, mock_minio):
    first_headers = await register_and_login(client, "retention-first@test.com")
    second_headers = await register_and_login(client, "retention-second@test.com")
    first_workspace = await create_workspace(client, first_headers)
    second_workspace = await create_workspace(client, second_headers)
    second_category = await client.post(
        "/api/v1/governance/retention",
        json={
            "name": "Second workspace only",
            "retention_days": 365,
            "disposal_action": "review",
            "workspace_id": second_workspace,
        },
        headers=second_headers,
    )
    assert second_category.status_code == 201
    first_folder = await create_folder(client, first_headers, first_workspace)
    first_file = await client.post(
        "/api/v1/files/upload",
        files={"file": ("first.txt", io.BytesIO(b"first"), "text/plain")},
        data={"folder_id": first_folder},
        headers=first_headers,
    )
    assert first_file.status_code == 201

    unscoped = await client.get("/api/v1/governance/retention", headers=first_headers)
    assignment = await client.patch(
        f"/api/v1/lifecycle/files/{first_file.json()['id']}/retention",
        json={"retention_category_id": second_category.json()["id"]},
        headers=first_headers,
    )

    assert unscoped.status_code == 200
    assert second_category.json()["id"] not in {
        category["id"] for category in unscoped.json()
    }
    assert assignment.status_code in {403, 404}
