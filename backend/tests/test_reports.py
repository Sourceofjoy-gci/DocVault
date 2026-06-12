"""Reports module tests."""

import io
import uuid
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import AuditEntry, ResourcePermission, RetentionCategory, SavedSearch, User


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


async def register_user(client: AsyncClient, email: str, db_session, role: str = "editor") -> tuple[dict, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0]},
    )
    result = await db_session.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.role = role
    user_id = str(user.id)
    await db_session.commit()
    db_session.expire_all()
    login = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


async def seed_report_data(client: AsyncClient, db_session, mock_minio):
    admin_headers, admin = await register_user(client, "reports-admin@test.com", db_session, "admin")
    _, viewer_id = await register_user(client, "reports-viewer@test.com", db_session, "viewer")
    workspace = await client.post(
        "/api/v1/workspaces",
        json={"name": "Reports Workspace", "type": "records"},
        headers=admin_headers,
    )
    folder = await client.post(
        "/api/v1/folders",
        json={"name": "Reports Folder", "workspace_id": workspace.json()["id"]},
        headers=admin_headers,
    )
    content = b"report payload"
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("report.txt", io.BytesIO(content), "text/plain")},
        data={"folder_id": folder.json()["id"]},
        headers=admin_headers,
    )
    assert upload.status_code == 201, upload.text
    file_id = upload.json()["id"]

    db_session.add(
        ResourcePermission(
            subject_type="user",
            subject_id=uuid.UUID(viewer_id),
            resource_type="file",
            resource_id=uuid.UUID(file_id),
            permission_level="viewer",
            granted_by_id=uuid.UUID(admin),
        )
    )
    db_session.add(
        RetentionCategory(
            name="Reports Retention",
            retention_days=30,
            disposal_action="review",
            workspace_id=uuid.UUID(workspace.json()["id"]),
        )
    )
    db_session.add(
        SavedSearch(user_id=uuid.UUID(admin), name="Recent reports", query="report", filters={})
    )
    db_session.add(
        AuditEntry(user_id=uuid.UUID(admin), action="report.seed", resource_type="file", resource_id=uuid.UUID(file_id))
    )
    await db_session.commit()
    return admin_headers, workspace.json()["id"], len(content)


@pytest.mark.asyncio
async def test_reports_reject_non_admin_users(client: AsyncClient, db_session):
    headers, _ = await register_user(client, "reports-editor@test.com", db_session, "editor")

    response = await client.get("/api/v1/reports/usage", headers=headers)

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_reports_return_usage_sharing_audit_retention_search_storage_and_activity(
    client: AsyncClient, db_session, mock_minio
):
    headers, workspace_id, file_size = await seed_report_data(client, db_session, mock_minio)

    usage = await client.get("/api/v1/reports/usage", headers=headers)
    sharing = await client.get("/api/v1/reports/sharing", headers=headers)
    audit = await client.get("/api/v1/reports/audit", headers=headers)
    retention = await client.get("/api/v1/reports/retention", headers=headers)
    search = await client.get("/api/v1/reports/search", headers=headers)
    storage = await client.get("/api/v1/reports/storage", headers=headers)
    activity = await client.get("/api/v1/reports/user-activity", headers=headers)
    export = await client.get("/api/v1/reports/export.csv", params={"report": "usage"}, headers=headers)

    assert usage.status_code == 200, usage.text
    assert usage.json()["file_count"] == 1
    assert usage.json()["storage_bytes"] == file_size
    assert usage.json()["workspace_count"] == 1
    assert sharing.status_code == 200
    assert sharing.json()["shared_file_count"] == 1
    assert audit.status_code == 200
    assert audit.json()["total_events"] >= 1
    assert "report.seed" in audit.json()["events_by_action"]
    assert retention.status_code == 200
    assert retention.json()["retention_category_count"] == 1
    assert search.status_code == 200
    assert search.json()["saved_search_count"] == 1
    assert storage.status_code == 200
    assert any(item["workspace_id"] == workspace_id and item["storage_bytes"] == file_size for item in storage.json()["workspaces"])
    assert activity.status_code == 200
    assert any(item["email"] == "reports-admin@test.com" and item["uploaded_files"] == 1 for item in activity.json()["users"])
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("text/csv")
    assert "metric,value" in export.text
