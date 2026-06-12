"""Storage management and quota tests."""

import io
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import User


class MockMinIOClient:
    def __init__(self):
        self._storage: dict[str, bytes] = {}
        self._buckets: set[str] = set()

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        self._storage[Key] = Body.read()
        return MagicMock()

    def get_object(self, Bucket, Key):
        data = self._storage.get(Key, b"")
        obj = MagicMock()
        obj.read.return_value = data
        obj.read_chunk = lambda size: [data[i:i + size] for i in range(0, len(data), size)]
        obj.close = MagicMock()
        return obj

    def head_bucket(self, Bucket):
        if Bucket not in self._buckets:
            raise Exception("Bucket does not exist")

    def create_bucket(self, Bucket):
        self._buckets.add(Bucket)

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"http://minio.mock/presigned/{Params['Key']}?expires={ExpiresIn}"


@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return mock_client


async def register_and_login(client: AsyncClient, email: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "Storage User"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def make_admin(client: AsyncClient, db_session, email: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "Storage Admin"},
    )
    result = await db_session.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.role = "admin"
    await db_session.commit()
    db_session.expire_all()
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def create_workspace_and_folder(client: AsyncClient, headers: dict) -> tuple[str, str]:
    workspace = await client.post(
        "/api/v1/workspaces",
        json={"name": "Quota Workspace", "type": "records"},
        headers=headers,
    )
    assert workspace.status_code == 201, workspace.text
    folder = await client.post(
        "/api/v1/folders",
        json={"name": "Quota Folder", "workspace_id": workspace.json()["id"]},
        headers=headers,
    )
    assert folder.status_code == 201, folder.text
    return workspace.json()["id"], folder.json()["id"]


async def upload_bytes(client: AsyncClient, headers: dict, folder_id: str, name: str, contents: bytes):
    return await client.post(
        "/api/v1/files/upload",
        files={"file": (name, io.BytesIO(contents), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )


@pytest.mark.asyncio
async def test_storage_admin_apis_reject_non_admin(client: AsyncClient):
    headers = await register_and_login(client, "storage-editor@test.com")

    response = await client.get("/api/v1/storage/summary", headers=headers)

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_workspace_quota_rejects_upload_over_limit(client: AsyncClient, db_session, mock_minio):
    headers = await make_admin(client, db_session, "storage-admin@test.com")
    workspace_id, folder_id = await create_workspace_and_folder(client, headers)

    quota = await client.post(
        "/api/v1/storage/quotas",
        json={"scope_type": "workspace", "scope_id": workspace_id, "limit_bytes": 10},
        headers=headers,
    )
    assert quota.status_code == 201, quota.text
    assert quota.json()["limit_bytes"] == 10

    first = await upload_bytes(client, headers, folder_id, "first.txt", b"123456")
    assert first.status_code == 201, first.text

    summary = await client.get(
        "/api/v1/storage/summary",
        params={"workspace_id": workspace_id},
        headers=headers,
    )
    assert summary.status_code == 200, summary.text
    assert summary.json()["total_storage_bytes"] == 6
    assert summary.json()["file_count"] == 1

    second = await upload_bytes(client, headers, folder_id, "second.txt", b"12345")
    assert second.status_code == 413
    assert "quota" in second.json()["detail"].lower()


@pytest.mark.asyncio
async def test_storage_quota_configuration_crud(client: AsyncClient, db_session):
    headers = await make_admin(client, db_session, "storage-crud-admin@test.com")

    created = await client.post(
        "/api/v1/storage/quotas",
        json={"scope_type": "global", "limit_bytes": 1024},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    quota_id = created.json()["id"]

    listed = await client.get("/api/v1/storage/quotas", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == quota_id for item in listed.json())

    updated = await client.patch(
        f"/api/v1/storage/quotas/{quota_id}",
        json={"limit_bytes": 2048},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["limit_bytes"] == 2048
