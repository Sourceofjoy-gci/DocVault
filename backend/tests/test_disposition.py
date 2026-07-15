"""Disposition queue, approval, and certificate tests."""

import io
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select

import app.models as models
from app.services import rbac


async def register_and_login(client: AsyncClient, email: str, db_session=None, role: str | None = None) -> tuple[dict, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0]},
    )
    if role and db_session is not None:
        result = await db_session.execute(select(models.User).where(models.User.email == email))
        user = result.scalar_one()
        user.role = role
        if role == "admin":
            await rbac.assign_role_to_user(
                db_session, target_user_id=user.id, role_slug="master", assigned_by=user.id
            )
        await db_session.commit()
        db_session.expire_all()
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    return headers, me.json()["id"]


class MockMinIOClient:
    def __init__(self):
        self._storage: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        self._storage[Key] = Body.read()
        return MagicMock()


@pytest.fixture
def mock_minio(monkeypatch):
    client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return client


async def create_due_file(client: AsyncClient, headers: dict) -> tuple[str, str]:
    workspace = await client.post(
        "/api/v1/workspaces",
        json={"name": "Disposition Workspace", "type": "records"},
        headers=headers,
    )
    ws_id = workspace.json()["id"]
    folder = await client.post(
        "/api/v1/folders",
        json={"name": "Records", "workspace_id": ws_id},
        headers=headers,
    )
    folder_id = folder.json()["id"]
    retention = await client.post(
        "/api/v1/governance/retention",
        json={"name": "Immediate review", "retention_days": 0, "disposal_action": "archive", "workspace_id": ws_id},
        headers=headers,
    )
    retention_id = retention.json()["id"]
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("record.txt", io.BytesIO(b"record"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload.json()["id"]
    policy = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/retention",
        json={"retention_category_id": retention_id, "version_retention_count": 3},
        headers=headers,
    )
    assert policy.status_code == 200
    return file_id, retention_id


@pytest.mark.asyncio
async def test_disposition_queue_generation_excludes_legal_hold(client: AsyncClient, db_session, mock_minio):
    admin_headers, _admin_id = await register_and_login(client, "disposition-admin@test.com", db_session, role="admin")
    due_file_id, _retention_id = await create_due_file(client, admin_headers)
    held_file_id, _held_retention_id = await create_due_file(client, admin_headers)
    await client.post(
        "/api/v1/governance/legal-holds",
        json={"file_id": held_file_id, "reason": "active case"},
        headers=admin_headers,
    )

    generated = await client.post("/api/v1/disposition/generate", headers=admin_headers)

    assert generated.status_code == 201
    file_ids = {item["file_id"] for item in generated.json()}
    assert due_file_id in file_ids
    assert held_file_id not in file_ids


@pytest.mark.asyncio
async def test_disposition_approval_completion_and_certificate(client: AsyncClient, db_session, mock_minio):
    admin_headers, admin_id = await register_and_login(client, "disposition-flow@test.com", db_session, role="admin")
    file_id, retention_id = await create_due_file(client, admin_headers)
    generated = await client.post("/api/v1/disposition/generate", headers=admin_headers)
    disposition_id = generated.json()[0]["id"]

    approved = await client.post(
        f"/api/v1/disposition/{disposition_id}/approve",
        json={"reason": "retention met"},
        headers=admin_headers,
    )
    completed = await client.post(
        f"/api/v1/disposition/{disposition_id}/complete",
        json={"action": "archive", "reason": "archived by records officer"},
        headers=admin_headers,
    )
    certificate = await client.get(f"/api/v1/disposition/{disposition_id}/certificate", headers=admin_headers)

    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["certificate"]["file_id"] == file_id
    assert completed.json()["certificate"]["approved_by_id"] == admin_id
    assert completed.json()["certificate"]["action_taken"] == "archive"
    assert completed.json()["certificate"]["retention_category_id"] == retention_id
    assert certificate.status_code == 200
    assert certificate.json()["file_id"] == file_id


@pytest.mark.asyncio
async def test_disposition_rejection(client: AsyncClient, db_session, mock_minio):
    admin_headers, _admin_id = await register_and_login(client, "disposition-reject@test.com", db_session, role="admin")
    await create_due_file(client, admin_headers)
    generated = await client.post("/api/v1/disposition/generate", headers=admin_headers)
    disposition_id = generated.json()[0]["id"]

    rejected = await client.post(
        f"/api/v1/disposition/{disposition_id}/reject",
        json={"reason": "missing approval package"},
        headers=admin_headers,
    )

    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"


@pytest.mark.asyncio
async def test_disposition_completion_rechecks_active_legal_hold(client: AsyncClient, db_session, mock_minio):
    admin_headers, _ = await register_and_login(client, "disposition-hold-race@test.com", db_session, role="admin")
    file_id, _ = await create_due_file(client, admin_headers)
    generated = await client.post("/api/v1/disposition/generate", headers=admin_headers)
    disposition_id = generated.json()[0]["id"]
    await client.post(
        f"/api/v1/disposition/{disposition_id}/approve",
        json={"reason": "retention met"},
        headers=admin_headers,
    )
    hold = await client.post(
        "/api/v1/governance/legal-holds",
        json={"file_id": file_id, "reason": "litigation started"},
        headers=admin_headers,
    )

    completed = await client.post(
        f"/api/v1/disposition/{disposition_id}/complete",
        json={"action": "destroy"},
        headers=admin_headers,
    )

    assert hold.status_code == 201
    assert completed.status_code == 409
    assert "legal hold" in completed.json()["detail"].lower()
