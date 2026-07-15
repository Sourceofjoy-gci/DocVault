"""Backup and restore operation tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import User
from app.services import rbac


async def auth_headers(client: AsyncClient, db_session, email: str, role: str = "editor") -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0]},
    )
    result = await db_session.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.role = role
    if role == "admin":
        await rbac.assign_role_to_user(
            db_session, target_user_id=user.id, role_slug="master", assigned_by=user.id
        )
    await db_session.commit()
    db_session.expire_all()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_backup_job_creation_status_and_listing(client: AsyncClient, db_session):
    headers = await auth_headers(client, db_session, "backup-admin@test.com", role="admin")

    created = await client.post(
        "/api/v1/backups/jobs",
        json={"label": "nightly", "include_minio": True},
        headers=headers,
    )

    assert created.status_code == 201, created.text
    job = created.json()
    assert job["operation"] == "backup"
    assert job["status"] == "queued"
    assert job["parameters"]["label"] == "nightly"
    assert job["manifest"]["database"]["included"] is True
    assert job["manifest"]["minio"]["included"] is True

    fetched = await client.get(f"/api/v1/backups/jobs/{job['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == job["id"]

    listed = await client.get("/api/v1/backups/jobs", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == job["id"] for item in listed.json())


@pytest.mark.asyncio
async def test_restore_dry_run_reports_actions_without_queueing_execution(client: AsyncClient, db_session):
    headers = await auth_headers(client, db_session, "backup-dryrun-admin@test.com", role="admin")
    backup = await client.post(
        "/api/v1/backups/jobs",
        json={"label": "before-restore", "include_minio": True},
        headers=headers,
    )
    backup_id = backup.json()["id"]

    restored = await client.post(
        f"/api/v1/backups/jobs/{backup_id}/restore",
        json={"dry_run": True, "target": "staging"},
        headers=headers,
    )

    assert restored.status_code == 201, restored.text
    job = restored.json()
    assert job["operation"] == "restore"
    assert job["status"] == "completed"
    assert job["source_backup_id"] == backup_id
    assert job["parameters"]["dry_run"] is True
    assert job["result"]["dry_run"] is True
    assert "database" in job["result"]["validated_components"]
    assert "minio" in job["result"]["validated_components"]


@pytest.mark.asyncio
async def test_restore_execution_requires_admin_and_queues_job(client: AsyncClient, db_session):
    admin = await auth_headers(client, db_session, "backup-exec-admin@test.com", role="admin")
    editor = await auth_headers(client, db_session, "backup-exec-editor@test.com", role="editor")
    backup = await client.post(
        "/api/v1/backups/jobs",
        json={"label": "production-snapshot", "include_minio": False},
        headers=admin,
    )
    backup_id = backup.json()["id"]

    denied = await client.post(
        f"/api/v1/backups/jobs/{backup_id}/restore",
        json={"dry_run": False, "target": "production"},
        headers=editor,
    )
    assert denied.status_code == 403

    queued = await client.post(
        f"/api/v1/backups/jobs/{backup_id}/restore",
        json={"dry_run": False, "target": "production"},
        headers=admin,
    )
    assert queued.status_code == 201, queued.text
    job = queued.json()
    assert job["operation"] == "restore"
    assert job["status"] == "queued"
    assert job["parameters"]["dry_run"] is False
    assert job["result"]["message"] == "Restore queued"
