"""Import and export job tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import User
from app.services import rbac


async def admin_headers(client: AsyncClient, db_session) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": "import-export-admin@test.com", "password": "password123", "display_name": "Import Admin"},
    )
    result = await db_session.execute(select(User).where(User.email == "import-export-admin@test.com"))
    user = result.scalar_one()
    user.role = "admin"
    await rbac.assign_role_to_user(
        db_session, target_user_id=user.id, role_slug="master", assigned_by=user.id
    )
    await db_session.commit()
    db_session.expire_all()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "import-export-admin@test.com", "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    response = await client.post(
        "/api/v1/workspaces",
        json={"name": "Import Export Workspace", "type": "records"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.mark.asyncio
async def test_import_job_creation_and_status_reporting(client: AsyncClient, db_session):
    headers = await admin_headers(client, db_session)
    workspace_id = await create_workspace(client, headers)

    created = await client.post(
        "/api/v1/imports/jobs",
        json={"workspace_id": workspace_id, "source_uri": "s3://legacy-bucket/batch-001"},
        headers=headers,
    )

    assert created.status_code == 201, created.text
    job = created.json()
    assert job["job_type"] == "import"
    assert job["status"] == "queued"
    assert job["parameters"]["source_uri"] == "s3://legacy-bucket/batch-001"

    fetched = await client.get(f"/api/v1/imports/jobs/{job['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == job["id"]


@pytest.mark.asyncio
async def test_export_job_creation_and_download(client: AsyncClient, db_session):
    headers = await admin_headers(client, db_session)
    workspace_id = await create_workspace(client, headers)

    created = await client.post(
        "/api/v1/exports/jobs",
        json={"workspace_id": workspace_id, "format": "manifest-json"},
        headers=headers,
    )

    assert created.status_code == 201, created.text
    job = created.json()
    assert job["job_type"] == "export"
    assert job["status"] == "completed"
    assert job["parameters"]["format"] == "manifest-json"

    downloaded = await client.get(f"/api/v1/exports/jobs/{job['id']}/download", headers=headers)
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.headers["content-type"].startswith("application/json")
    assert downloaded.json()["workspace_id"] == workspace_id
