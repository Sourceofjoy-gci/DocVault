"""Defensive checker for administrator-managed quarantine state."""

import io
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

import app.models as models
from app.services import rbac


async def register_and_login(
    client: AsyncClient,
    email: str,
    db_session=None,
    role: str | None = None,
) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "display_name": email.split("@")[0],
        },
    )
    if role and db_session is not None:
        result = await db_session.execute(
            select(models.User).where(models.User.email == email)
        )
        user = result.scalar_one()
        user.role = role
        if role == "admin":
            await rbac.assign_role_to_user(
                db_session, target_user_id=user.id, role_slug="master", assigned_by=user.id
            )
        await db_session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_non_admin_cannot_change_admin_quarantine_state(
    client: AsyncClient,
    db_session,
    monkeypatch,
):
    """The file marker must remain quarantined until an admin releases it."""
    storage = {}

    class MockMinIO:
        def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
            storage[Key] = Body.read()

    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: MockMinIO())
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")

    editor = await register_and_login(client, "state-check-editor@test.com")
    admin = await register_and_login(
        client, "state-check-admin@test.com", db_session, role="admin"
    )
    workspace = await client.post(
        "/api/v1/workspaces",
        json={"name": "State integrity check", "type": "personal"},
        headers=editor,
    )
    folder = await client.post(
        "/api/v1/folders",
        json={"name": "Quarantine", "workspace_id": workspace.json()["id"]},
        headers=editor,
    )
    uploaded = await client.post(
        "/api/v1/files/upload",
        files={"file": ("sample.txt", io.BytesIO(b"harmless-test"), "text/plain")},
        data={"folder_id": folder.json()["id"]},
        headers=editor,
    )
    file_id = uploaded.json()["id"]
    version_id = uploaded.json()["current_version_id"]

    quarantined = await client.post(
        f"/api/v1/security/versions/{version_id}/quarantine",
        json={"reason": "local state-integrity regression"},
        headers=admin,
    )
    assert quarantined.status_code == 200

    response = await client.patch(
        f"/api/v1/lifecycle/files/{file_id}/state",
        json={"state": "scanning"},
        headers=editor,
    )

    record_result = await db_session.execute(
        select(models.FileRecord).where(models.FileRecord.id == uuid.UUID(file_id))
    )
    version_result = await db_session.execute(
        select(models.FileVersion).where(models.FileVersion.id == uuid.UUID(version_id))
    )
    record = record_result.scalar_one()
    version = version_result.scalar_one()

    assert response.status_code in {403, 409}, (
        "non-admin lifecycle mutation must fail closed; "
        f"received HTTP {response.status_code}"
    )
    assert record.lifecycle_state == "quarantined"
    assert version.virus_scan_status == "quarantined"
