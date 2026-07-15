"""API token tests."""

import datetime
import hashlib
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import ApiToken, User


async def auth_headers(client: AsyncClient, email: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "Token User"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_api_token_creation_hashes_token_and_authenticates(client: AsyncClient, db_session):
    headers = await auth_headers(client, "token-owner@test.com")

    created = await client.post(
        "/api/v1/api-tokens",
        json={"name": "Automation", "scopes": ["files:read", "tokens:read"]},
        headers=headers,
    )

    assert created.status_code == 201, created.text
    data = created.json()
    raw_token = data["token"]
    assert raw_token.startswith("dv_")
    assert data["name"] == "Automation"
    assert data["scopes"] == ["files:read", "tokens:read"]

    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    result = await db_session.execute(select(ApiToken).where(ApiToken.id == uuid.UUID(data["id"])))
    stored = result.scalar_one()
    assert stored.token_hash == token_hash
    assert stored.token_hash != raw_token

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {raw_token}"})
    assert me.status_code == 200, me.text
    assert me.json()["email"] == "token-owner@test.com"


@pytest.mark.asyncio
async def test_api_token_scopes_and_revocation(client: AsyncClient):
    headers = await auth_headers(client, "token-scope@test.com")

    limited = await client.post(
        "/api/v1/api-tokens",
        json={"name": "Limited", "scopes": ["files:read"]},
        headers=headers,
    )
    assert limited.status_code == 201, limited.text
    limited_token = limited.json()["token"]

    denied = await client.get("/api/v1/api-tokens", headers={"Authorization": f"Bearer {limited_token}"})
    assert denied.status_code == 403

    privileged = await client.post(
        "/api/v1/api-tokens",
        json={"name": "Reader", "scopes": ["tokens:read"]},
        headers=headers,
    )
    privileged_token = privileged.json()["token"]
    listed = await client.get("/api/v1/api-tokens", headers={"Authorization": f"Bearer {privileged_token}"})
    assert listed.status_code == 200
    assert any(item["name"] == "Reader" for item in listed.json())

    revoked = await client.delete(f"/api/v1/api-tokens/{privileged.json()['id']}", headers=headers)
    assert revoked.status_code == 204

    after_revoke = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {privileged_token}"})
    assert after_revoke.status_code == 401


@pytest.mark.asyncio
async def test_narrow_api_token_cannot_reach_admin_security_action(
    client: AsyncClient, db_session
):
    headers = await auth_headers(client, "admin-token-scope@test.com")
    result = await db_session.execute(
        select(User).where(User.email == "admin-token-scope@test.com")
    )
    owner = result.scalar_one()
    owner.role = "admin"
    await db_session.commit()

    created = await client.post(
        "/api/v1/api-tokens",
        json={"name": "Read only", "scopes": ["files:read"]},
        headers=headers,
    )
    token = created.json()["token"]

    response = await client.delete(
        f"/api/v1/security/versions/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_api_token_cannot_delegate_wider_scopes(client: AsyncClient):
    headers = await auth_headers(client, "token-delegation-scope@test.com")
    parent = await client.post(
        "/api/v1/api-tokens",
        json={"name": "Delegator", "scopes": ["tokens:write"]},
        headers=headers,
    )

    response = await client.post(
        "/api/v1/api-tokens",
        json={"name": "Wider child", "scopes": ["*"]},
        headers={"Authorization": f"Bearer {parent.json()['token']}"},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_api_token_cannot_delegate_beyond_parent_expiry(client: AsyncClient):
    headers = await auth_headers(client, "token-delegation-expiry@test.com")
    parent_expiry = datetime.datetime.utcnow() + datetime.timedelta(hours=1)
    parent = await client.post(
        "/api/v1/api-tokens",
        json={
            "name": "Short delegator",
            "scopes": ["tokens:write"],
            "expires_at": parent_expiry.isoformat(),
        },
        headers=headers,
    )

    response = await client.post(
        "/api/v1/api-tokens",
        json={"name": "Unbounded child", "scopes": ["tokens:write"]},
        headers={"Authorization": f"Bearer {parent.json()['token']}"},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_api_token_can_delegate_subset_with_bounded_expiry(client: AsyncClient):
    headers = await auth_headers(client, "token-delegation-valid@test.com")
    parent_expiry = datetime.datetime.utcnow() + datetime.timedelta(hours=2)
    child_expiry = datetime.datetime.utcnow() + datetime.timedelta(hours=1)
    parent = await client.post(
        "/api/v1/api-tokens",
        json={
            "name": "Bounded delegator",
            "scopes": ["tokens:write", "tokens:read"],
            "expires_at": parent_expiry.isoformat(),
        },
        headers=headers,
    )

    response = await client.post(
        "/api/v1/api-tokens",
        json={
            "name": "Bounded child",
            "scopes": ["tokens:read"],
            "expires_at": child_expiry.isoformat(),
        },
        headers={"Authorization": f"Bearer {parent.json()['token']}"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["scopes"] == ["tokens:read"]


@pytest.mark.asyncio
async def test_api_token_rejects_unknown_scope(client: AsyncClient):
    headers = await auth_headers(client, "token-invalid-scope@test.com")

    response = await client.post(
        "/api/v1/api-tokens",
        json={"name": "Invalid", "scopes": ["made-up:write"]},
        headers=headers,
    )

    assert response.status_code == 422
