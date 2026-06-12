"""System health dashboard tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import User


async def register_user(client: AsyncClient, email: str, db_session, role: str = "editor") -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "System User"},
    )
    result = await db_session.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.role = role
    await db_session.commit()
    db_session.expire_all()
    login = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_system_health_rejects_non_admin(client: AsyncClient, db_session):
    headers = await register_user(client, "system-editor@test.com", db_session, "editor")

    response = await client.get("/api/v1/system/health", headers=headers)

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_system_health_reports_all_services(client: AsyncClient, db_session):
    headers = await register_user(client, "system-admin@test.com", db_session, "admin")

    response = await client.get("/api/v1/system/health", headers=headers)

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] in {"healthy", "degraded"}
    assert set(data["checks"]) == {"database", "minio", "redis", "celery", "opensearch", "migrations"}
    for check in data["checks"].values():
      assert check["status"] in {"ok", "degraded", "error"}
      assert "message" in check
