"""Storage management and quota tests."""

import io
import zipfile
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
    monkeypatch.setattr("app.api.v1.uploads.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.uploads.get_bucket", lambda: "docuvault")
    monkeypatch.setattr("app.api.v1.upload_requests.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.upload_requests.get_bucket", lambda: "docuvault")
    return mock_client


async def register_and_login(client: AsyncClient, email: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "Storage User"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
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
        json={"email": email, "password": "password123"},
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


@pytest.mark.asyncio
async def test_workspace_quota_counts_historical_versions(client: AsyncClient, db_session, mock_minio):
    headers = await make_admin(client, db_session, "version-quota-admin@test.com")
    workspace_id, folder_id = await create_workspace_and_folder(client, headers)
    await client.post(
        "/api/v1/storage/quotas",
        json={"scope_type": "workspace", "scope_id": workspace_id, "limit_bytes": 10},
        headers=headers,
    )
    first = await upload_bytes(client, headers, folder_id, "record.txt", b"123456")

    version = await client.post(
        f"/api/v1/files/{first.json()['id']}/versions",
        files={"file": ("record.txt", io.BytesIO(b"12345"), "text/plain")},
        headers=headers,
    )

    assert version.status_code == 413
    assert "quota" in version.json()["detail"].lower()


@pytest.mark.asyncio
async def test_workspace_quota_counts_restored_version_objects(client: AsyncClient, db_session, mock_minio):
    headers = await make_admin(client, db_session, "restore-quota-admin@test.com")
    workspace_id, folder_id = await create_workspace_and_folder(client, headers)
    await client.post(
        "/api/v1/storage/quotas",
        json={"scope_type": "workspace", "scope_id": workspace_id, "limit_bytes": 10},
        headers=headers,
    )
    first = await upload_bytes(client, headers, folder_id, "record.txt", b"123456")
    versions = await client.get(f"/api/v1/files/{first.json()['id']}/versions", headers=headers)

    restored = await client.post(
        f"/api/v1/files/{first.json()['id']}/restore/{versions.json()[0]['id']}",
        headers=headers,
    )

    assert restored.status_code == 413
    assert "quota" in restored.json()["detail"].lower()


@pytest.mark.asyncio
async def test_workspace_quota_applies_to_resumable_and_public_uploads(client: AsyncClient, db_session, mock_minio):
    headers = await make_admin(client, db_session, "alternate-quota-admin@test.com")
    workspace_id, folder_id = await create_workspace_and_folder(client, headers)
    await client.post(
        "/api/v1/storage/quotas",
        json={"scope_type": "workspace", "scope_id": workspace_id, "limit_bytes": 4},
        headers=headers,
    )
    resumable = await client.post(
        "/api/v1/uploads/sessions",
        json={"file_name": "five.bin", "size_bytes": 5, "folder_id": folder_id, "total_chunks": 1, "chunk_size": 5},
        headers=headers,
    )
    request = await client.post(
        "/api/v1/upload-requests",
        json={"folder_id": folder_id, "max_uses": 1},
        headers=headers,
    )
    public = await client.post(
        f"/api/v1/upload-requests/public/{request.json()['token']}/upload",
        files={"file": ("five.bin", io.BytesIO(b"12345"), "text/plain")},
    )

    assert resumable.status_code == 413
    assert public.status_code == 413


@pytest.mark.asyncio
async def test_active_resumable_sessions_reserve_workspace_quota(client: AsyncClient, db_session, mock_minio):
    headers = await make_admin(client, db_session, "session-reservation-admin@test.com")
    workspace_id, folder_id = await create_workspace_and_folder(client, headers)
    await client.post(
        "/api/v1/storage/quotas",
        json={"scope_type": "workspace", "scope_id": workspace_id, "limit_bytes": 6},
        headers=headers,
    )
    first = await client.post(
        "/api/v1/uploads/sessions",
        json={"file_name": "first.bin", "size_bytes": 4, "folder_id": folder_id, "total_chunks": 1, "chunk_size": 4},
        headers=headers,
    )
    second = await client.post(
        "/api/v1/uploads/sessions",
        json={"file_name": "second.bin", "size_bytes": 4, "folder_id": folder_id, "total_chunks": 1, "chunk_size": 4},
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 413


@pytest.mark.asyncio
async def test_zip_extraction_quota_uses_expanded_size(client: AsyncClient, db_session, mock_minio):
    headers = await make_admin(client, db_session, "zip-quota-admin@test.com")
    workspace_id, folder_id = await create_workspace_and_folder(client, headers)
    await client.post(
        "/api/v1/storage/quotas",
        json={"scope_type": "workspace", "scope_id": workspace_id, "limit_bytes": 150},
        headers=headers,
    )
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("expanded.txt", b"A" * 1_000)

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("archive.zip", io.BytesIO(archive.getvalue()), "application/zip")},
        data={"folder_id": folder_id, "zip_mode": "extract"},
        headers=headers,
    )

    assert response.status_code == 413
    assert "quota" in response.json()["detail"].lower()
