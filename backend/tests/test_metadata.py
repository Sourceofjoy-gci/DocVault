"""Metadata API tests."""

import io
import json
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
        json={"name": "Metadata Workspace", "type": "personal"},
        headers=headers,
    )
    return response.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, workspace_id: str) -> str:
    response = await client.post(
        "/api/v1/folders",
        json={"name": "Metadata Folder", "workspace_id": workspace_id},
        headers=headers,
    )
    return response.json()["id"]


class MockMinIOClient:
    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        Body.read()
        return MagicMock()

    def get_object(self, Bucket, Key):
        obj = MagicMock()
        obj.read.return_value = b""
        obj.close = MagicMock()
        return obj

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"http://minio.mock/{Params['Key']}?expires={ExpiresIn}"


@pytest.fixture
def mock_minio(monkeypatch):
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: MockMinIOClient())
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")


@pytest.mark.asyncio
async def test_required_metadata_blocks_upload_without_value(client: AsyncClient, mock_minio):
    headers = await register_and_login(client, "metadata-required@test.com")
    workspace_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, workspace_id)
    field_resp = await client.post(
        "/api/v1/metadata",
        json={"name": "Department", "field_type": "text", "is_required": True, "workspace_id": workspace_id},
        headers=headers,
    )
    assert field_resp.status_code == 201

    upload_resp = await client.post(
        "/api/v1/files/upload",
        files={"file": ("missing-metadata.txt", io.BytesIO(b"body"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )

    assert upload_resp.status_code == 422
    assert "required metadata" in upload_resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_required_metadata_upload_persists_values(client: AsyncClient, mock_minio):
    headers = await register_and_login(client, "metadata-upload@test.com")
    workspace_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, workspace_id)
    field_resp = await client.post(
        "/api/v1/metadata",
        json={"name": "Department", "field_type": "text", "is_required": True, "workspace_id": workspace_id},
        headers=headers,
    )
    field_id = field_resp.json()["id"]

    upload_resp = await client.post(
        "/api/v1/files/upload",
        files={"file": ("with-metadata.txt", io.BytesIO(b"body"), "text/plain")},
        data={"folder_id": folder_id, "metadata_values": json.dumps({field_id: "Finance"})},
        headers=headers,
    )
    file_id = upload_resp.json()["id"]
    metadata_resp = await client.get(f"/api/v1/metadata/files/{file_id}", headers=headers)

    assert upload_resp.status_code == 201
    assert metadata_resp.status_code == 200
    assert metadata_resp.json()[0]["field_id"] == field_id
    assert metadata_resp.json()[0]["value"] == "Finance"


@pytest.mark.asyncio
async def test_metadata_value_validates_number_rules(client: AsyncClient, mock_minio):
    headers = await register_and_login(client, "metadata-validate@test.com")
    workspace_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, workspace_id)
    upload_resp = await client.post(
        "/api/v1/files/upload",
        files={"file": ("rules.txt", io.BytesIO(b"body"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_resp.json()["id"]
    field_resp = await client.post(
        "/api/v1/metadata",
        json={
            "name": "Retention Years",
            "field_type": "number",
            "workspace_id": workspace_id,
            "validation_rules": {"min": 1, "max": 10},
        },
        headers=headers,
    )
    field_id = field_resp.json()["id"]

    invalid_resp = await client.post(
        "/api/v1/metadata/values",
        json={"file_id": file_id, "field_id": field_id, "value": 12},
        headers=headers,
    )
    valid_resp = await client.post(
        "/api/v1/metadata/values",
        json={"file_id": file_id, "field_id": field_id, "value": 5},
        headers=headers,
    )

    assert invalid_resp.status_code == 422
    assert valid_resp.status_code == 201
    assert valid_resp.json()["value"] == 5
