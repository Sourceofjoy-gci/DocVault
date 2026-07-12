"""Auth API tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import AuditEntry, User, Workspace
from app.services import rbac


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


async def make_system_administrator(client: AsyncClient, db_session, email: str = "user-admin@test.com") -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "User Admin"},
    )
    result = await db_session.execute(select(User).where(User.email == email))
    admin = result.scalar_one()
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=admin.id,
        role_slug="system_administrator",
        assigned_by=admin.id,
    )
    await db_session.commit()
    return await login_headers(client, email)


@pytest.mark.asyncio
async def test_system_administrator_can_update_user_email_and_display_name(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session)
    await client.post(
        "/api/v1/auth/register",
        json={"email": "editable-user@test.com", "password": "password123", "display_name": "Editable User"},
    )
    result = await db_session.execute(select(User).where(User.email == "editable-user@test.com"))
    target = result.scalar_one()

    response = await client.patch(
        f"/api/v1/users/{target.id}",
        json={"email": "renamed-user@test.com", "display_name": "Renamed User"},
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["email"] == "renamed-user@test.com"
    assert data["display_name"] == "Renamed User"


@pytest.mark.asyncio
async def test_system_administrator_cannot_update_user_to_duplicate_email(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session, "duplicate-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={"email": "first-user@test.com", "password": "password123", "display_name": "First User"},
    )
    await client.post(
        "/api/v1/auth/register",
        json={"email": "second-user@test.com", "password": "password123", "display_name": "Second User"},
    )
    result = await db_session.execute(select(User).where(User.email == "second-user@test.com"))
    target = result.scalar_one()

    response = await client.patch(
        f"/api/v1/users/{target.id}",
        json={"email": "first-user@test.com"},
        headers=admin_headers,
    )

    assert response.status_code == 409


@pytest.mark.asyncio
async def test_system_administrator_can_reset_another_users_password(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session, "password-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={"email": "password-target@test.com", "password": "oldpassword123", "display_name": "Password Target"},
    )
    result = await db_session.execute(select(User).where(User.email == "password-target@test.com"))
    target = result.scalar_one()

    response = await client.post(
        f"/api/v1/users/{target.id}/reset-password",
        json={"new_password": "newpassword123"},
        headers=admin_headers,
    )
    old_login = await client.post(
        "/api/v1/auth/login",
        params={"email": "password-target@test.com", "password": "oldpassword123"},
    )
    new_login = await client.post(
        "/api/v1/auth/login",
        params={"email": "password-target@test.com", "password": "newpassword123"},
    )

    assert response.status_code == 204, response.text
    assert old_login.status_code == 401
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_system_administrator_cannot_reset_own_password_from_admin_endpoint(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session, "self-reset-admin@test.com")
    result = await db_session.execute(select(User).where(User.email == "self-reset-admin@test.com"))
    admin = result.scalar_one()

    response = await client.post(
        f"/api/v1/users/{admin.id}/reset-password",
        json={"new_password": "newpassword123"},
        headers=admin_headers,
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_system_administrator_can_permanently_delete_inactive_user_without_owned_content(
    client: AsyncClient,
    db_session,
):
    admin_headers = await make_system_administrator(client, db_session, "permanent-delete-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "inactive-delete-target@test.com",
            "password": "password123",
            "display_name": "Inactive Delete Target",
        },
    )
    result = await db_session.execute(select(User).where(User.email == "inactive-delete-target@test.com"))
    target = result.scalar_one()
    target.is_active = False
    audit_entry = AuditEntry(
        user_id=target.id,
        action="login",
        resource_type="user",
        resource_id=target.id,
        metadata_={"email": target.email},
    )
    db_session.add(audit_entry)
    await db_session.commit()

    response = await client.delete(f"/api/v1/users/{target.id}/permanent", headers=admin_headers)

    assert response.status_code == 204, response.text
    deleted_result = await db_session.execute(select(User).where(User.email == "inactive-delete-target@test.com"))
    assert deleted_result.scalar_one_or_none() is None
    audit_result = await db_session.execute(select(AuditEntry).where(AuditEntry.id == audit_entry.id))
    assert audit_result.scalar_one().user_id is None


@pytest.mark.asyncio
async def test_system_administrator_cannot_permanently_delete_active_user(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session, "active-delete-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "active-delete-target@test.com",
            "password": "password123",
            "display_name": "Active Delete Target",
        },
    )
    result = await db_session.execute(select(User).where(User.email == "active-delete-target@test.com"))
    target = result.scalar_one()

    response = await client.delete(f"/api/v1/users/{target.id}/permanent", headers=admin_headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "Deactivate the user before permanent deletion"
    remaining_result = await db_session.execute(select(User).where(User.id == target.id))
    assert remaining_result.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_system_administrator_cannot_permanently_delete_user_with_owned_workspace(
    client: AsyncClient,
    db_session,
):
    admin_headers = await make_system_administrator(client, db_session, "owned-content-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "owned-content-target@test.com",
            "password": "password123",
            "display_name": "Owned Content Target",
        },
    )
    result = await db_session.execute(select(User).where(User.email == "owned-content-target@test.com"))
    target = result.scalar_one()
    target.is_active = False
    db_session.add(Workspace(name="Target Workspace", type="personal", owner_id=target.id))
    await db_session.commit()

    response = await client.delete(f"/api/v1/users/{target.id}/permanent", headers=admin_headers)

    assert response.status_code == 409
    assert "workspaces" in response.json()["detail"]
    remaining_result = await db_session.execute(select(User).where(User.id == target.id))
    assert remaining_result.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_system_administrator_cannot_permanently_delete_own_account(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session, "self-delete-admin@test.com")
    result = await db_session.execute(select(User).where(User.email == "self-delete-admin@test.com"))
    admin = result.scalar_one()

    response = await client.delete(f"/api/v1/users/{admin.id}/permanent", headers=admin_headers)

    assert response.status_code == 400
    assert response.json()["detail"] == "Administrators cannot permanently delete their own account"
