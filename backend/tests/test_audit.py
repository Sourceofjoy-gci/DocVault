"""Audit API and export tests."""

import datetime
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

import app.models as models


async def register_and_login(
    client: AsyncClient,
    email: str,
    db_session=None,
    role: str | None = None,
) -> tuple[dict, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0]},
    )
    if role and db_session is not None:
        result = await db_session.execute(select(models.User).where(models.User.email == email))
        user = result.scalar_one()
        user.role = role
        await db_session.commit()
        db_session.expire_all()
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    return headers, me.json()["id"]


async def add_audit_entry(
    db_session,
    *,
    user_id: str | None,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID,
    created_at: datetime.datetime,
):
    entry = models.AuditEntry(
        user_id=uuid.UUID(user_id) if user_id else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address="127.0.0.1",
        user_agent="pytest",
        metadata_={"source": "test"},
        created_at=created_at,
    )
    db_session.add(entry)
    await db_session.commit()
    return entry


@pytest.mark.asyncio
async def test_audit_filters_by_user_action_resource_and_date(client: AsyncClient, db_session):
    admin_headers, _admin_id = await register_and_login(client, "audit-admin@test.com", db_session, role="admin")
    _user_headers, user_id = await register_and_login(client, "audit-user@test.com")
    resource_id = uuid.uuid4()
    now = datetime.datetime.utcnow()
    await add_audit_entry(
        db_session,
        user_id=user_id,
        action="upload",
        resource_type="file",
        resource_id=resource_id,
        created_at=now - datetime.timedelta(hours=1),
    )
    await add_audit_entry(
        db_session,
        user_id=user_id,
        action="download",
        resource_type="file",
        resource_id=resource_id,
        created_at=now - datetime.timedelta(days=5),
    )
    response = await client.get(
        "/api/v1/audit",
        params={
            "user_id": user_id,
            "action": "upload",
            "resource_type": "file",
            "resource_id": str(resource_id),
            "date_from": (now - datetime.timedelta(days=1)).isoformat(),
            "date_to": (now + datetime.timedelta(days=1)).isoformat(),
        },
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["action"] == "upload"
    assert body["items"][0]["metadata"] == {"source": "test"}


@pytest.mark.asyncio
async def test_audit_requires_admin(client: AsyncClient, db_session):
    user_headers, _user_id = await register_and_login(client, "audit-denied@test.com")

    response = await client.get("/api/v1/audit", headers=user_headers)

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_audit_csv_export(client: AsyncClient, db_session):
    admin_headers, admin_id = await register_and_login(client, "audit-export-admin@test.com", db_session, role="admin")
    resource_id = uuid.uuid4()
    await add_audit_entry(
        db_session,
        user_id=admin_id,
        action="download",
        resource_type="file",
        resource_id=resource_id,
        created_at=datetime.datetime.utcnow(),
    )

    response = await client.get(
        "/api/v1/audit/export.csv",
        params={"action": "download"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "id,user_id,action,resource_type,resource_id,ip_address,user_agent,created_at" in response.text
    assert "download" in response.text
