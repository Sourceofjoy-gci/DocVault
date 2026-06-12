"""Auth API tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import User


async def login_headers(client: AsyncClient, email: str, password: str = "password123") -> dict:
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": password},
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_register_success(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "newuser@test.com", "password": "password123", "display_name": "New User"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "newuser@test.com"
    assert "id" in data
    assert data["role"] == "editor"


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "duplicate@test.com", "password": "password123"},
    )
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "duplicate@test.com", "password": "different456"},
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_register_invalid_email(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "password123"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "loginuser@test.com", "password": "password123"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": "loginuser@test.com", "password": "password123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "wrongpass@test.com", "password": "correctpassword"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": "wrongpass@test.com", "password": "wrongpassword"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_user(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": "nobody@test.com", "password": "anypassword"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "refreshuser@test.com", "password": "password123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": "refreshuser@test.com", "password": "password123"},
    )
    refresh_token = login_resp.json()["refresh_token"]
    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_protected_endpoint_without_token(client: AsyncClient):
    response = await client.get("/api/v1/auth/me")
    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_protected_endpoint_with_valid_token(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "protecteduser@test.com", "password": "password123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": "protecteduser@test.com", "password": "password123"},
    )
    token = login_resp.json()["access_token"]
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "protecteduser@test.com"


@pytest.mark.asyncio
async def test_logout(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "logoutuser@test.com", "password": "password123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        params={"email": "logoutuser@test.com", "password": "password123"},
    )
    token = login_resp.json()["access_token"]
    response = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_admin_summary_requires_admin_role(client: AsyncClient, db_session):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "admin-summary-editor@test.com", "password": "password123", "display_name": "Editor"},
    )
    editor_headers = await login_headers(client, "admin-summary-editor@test.com")

    denied = await client.get("/api/v1/users/admin-summary", headers=editor_headers)
    assert denied.status_code == 403

    await client.post(
        "/api/v1/auth/register",
        json={"email": "admin-summary-admin@test.com", "password": "password123", "display_name": "Admin"},
    )
    result = await db_session.execute(select(User).where(User.email == "admin-summary-admin@test.com"))
    admin = result.scalar_one()
    admin.role = "admin"
    await db_session.commit()
    db_session.expire_all()
    admin_headers = await login_headers(client, "admin-summary-admin@test.com")

    allowed = await client.get("/api/v1/users/admin-summary", headers=admin_headers)
    assert allowed.status_code == 200, allowed.text
    data = allowed.json()
    assert data["total"] == 2
    assert data["active"] == 2
    assert data["admins"] == 1
    assert data["editors"] == 1
