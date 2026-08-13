"""Auth API tests."""

import datetime
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import settings
from app.core import decode_refresh_token, hash_password
import app.models as models
from app.models import AuditEntry, RefreshSession, User, Workspace
from app.services import rbac


async def login_headers(client: AsyncClient, email: str, password: str = "password123") -> dict:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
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
        json={"email": "loginuser@test.com", "password": "password123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" not in data
    assert data["token_type"] == "bearer"
    cookie = response.headers["set-cookie"]
    assert "refresh_token=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "wrongpass@test.com", "password": "correctpassword"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "wrongpass@test.com", "password": "wrongpassword"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_user(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@test.com", "password": "anypassword"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_rejects_credentials_in_query_string(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "query-login@test.com", "password": "password123"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": "query-login@test.com", "password": "password123"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_refresh_token(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "refreshuser@test.com", "password": "password123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "refreshuser@test.com", "password": "password123"},
    )
    original_cookie = login_resp.cookies["refresh_token"]
    response = await client.post("/api/v1/auth/refresh")
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" not in data
    assert response.cookies["refresh_token"] != original_cookie

    client.cookies.set("refresh_token", original_cookie)
    reused = await client.post("/api/v1/auth/refresh")
    assert reused.status_code == 401
    assert_refresh_cookie_deleted(reused)


@pytest.mark.asyncio
async def test_refresh_token_cannot_authenticate_as_bearer_access_token(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "refresh-purpose@test.com",
            "password": "password123",
            "display_name": "Refresh Purpose",
        },
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "refresh-purpose@test.com", "password": "password123"},
    )
    refresh_token = login.cookies["refresh_token"]

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )

    assert response.status_code == 401


def assert_refresh_cookie_deleted(response) -> None:
    cookie = response.headers["set-cookie"]
    assert 'refresh_token=""' in cookie
    assert "Max-Age=0" in cookie
    assert "Path=/api/v1/auth" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie


@pytest.mark.asyncio
async def test_expired_refresh_deletes_cookie(client: AsyncClient, db_session):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "expired-refresh@test.com", "password": "password123"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "expired-refresh@test.com", "password": "password123"},
    )
    refresh_cookie = login.cookies["refresh_token"]
    session_id = uuid.UUID(decode_refresh_token(refresh_cookie)["sid"])
    session = (await db_session.execute(
        select(RefreshSession).where(RefreshSession.id == session_id)
    )).scalar_one()
    session.expires_at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)
    await db_session.commit()

    response = await client.post("/api/v1/auth/refresh")
    assert response.status_code == 401
    assert_refresh_cookie_deleted(response)


@pytest.mark.asyncio
async def test_reused_rotated_token_revokes_other_active_sessions(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "reuse-family@test.com", "password": "password123"},
    )
    first = await client.post(
        "/api/v1/auth/login",
        json={"email": "reuse-family@test.com", "password": "password123"},
    )
    first_cookie = first.cookies["refresh_token"]
    second = await client.post(
        "/api/v1/auth/login",
        json={"email": "reuse-family@test.com", "password": "password123"},
    )
    second_cookie = second.cookies["refresh_token"]

    client.cookies.clear()
    client.cookies.set("refresh_token", first_cookie, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 200
    client.cookies.clear()
    client.cookies.set("refresh_token", first_cookie, path="/api/v1/auth")
    reuse = await client.post("/api/v1/auth/refresh")
    assert reuse.status_code == 401
    assert_refresh_cookie_deleted(reuse)
    client.cookies.clear()
    client.cookies.set("refresh_token", second_cookie, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "reuse-family@test.com", "password": "password123"},
    )
    new_cookie = new_login.cookies["refresh_token"]
    client.cookies.clear()
    client.cookies.set("refresh_token", first_cookie, path="/api/v1/auth")
    repeated_reuse = await client.post("/api/v1/auth/refresh")
    assert repeated_reuse.status_code == 401
    assert_refresh_cookie_deleted(repeated_reuse)
    client.cookies.clear()
    client.cookies.set("refresh_token", new_cookie, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 200


@pytest.mark.asyncio
async def test_logout_revokes_refresh_session(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "logout-session@test.com", "password": "password123"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "logout-session@test.com", "password": "password123"},
    )
    refresh_cookie = login.cookies["refresh_token"]
    response = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert response.status_code == 200
    assert 'refresh_token=""' in response.headers["set-cookie"]
    assert (await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )).status_code == 401

    client.cookies.set("refresh_token", refresh_cookie)
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


@pytest.mark.asyncio
async def test_logout_without_access_token_revokes_cookie_session_and_is_idempotent(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "cookie-logout@test.com", "password": "password123"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "cookie-logout@test.com", "password": "password123"},
    )
    refresh_cookie = login.cookies["refresh_token"]

    logout = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": "Bearer expired-or-invalid-access-token"},
    )
    assert logout.status_code == 200
    assert 'refresh_token=""' in logout.headers["set-cookie"]
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    client.cookies.clear()
    client.cookies.set("refresh_token", refresh_cookie, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


@pytest.mark.asyncio
async def test_public_registration_can_be_disabled(client: AsyncClient, monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_REGISTRATION_ENABLED", False)
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "closed@test.com", "password": "password123"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_bootstrap_admin_must_change_password_before_privileged_access(client: AsyncClient, db_session):
    admin = User(
        email="bootstrap-admin@test.com",
        password_hash=hash_password("temporary-password-123"),
        display_name="Bootstrap Admin",
        role="admin",
        is_active=True,
        must_change_password=True,
    )
    db_session.add(admin)
    await db_session.commit()

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "temporary-password-123"},
    )
    assert login.status_code == 200
    assert login.json()["password_change_required"] is True
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 403

    refreshed = await client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["password_change_required"] is True
    assert refreshed.json()["account_email"] == admin.email
    headers = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}

    changed = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "temporary-password-123", "new_password": "unique-new-password-456"},
    )
    assert changed.status_code == 204
    assert (await client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "unique-new-password-456"},
    )).status_code == 200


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
        json={"email": "protecteduser@test.com", "password": "password123"},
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
async def test_user_search_leaves_station_assignments_empty(client: AsyncClient, db_session):
    headers = await make_system_administrator(client, db_session, "station-search-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={"email": "station-search-target@test.com", "password": "password123", "display_name": "Station Search Target"},
    )
    target = (await db_session.execute(
        select(User).where(User.email == "station-search-target@test.com")
    )).scalar_one()
    db_session.add(models.UserAccessScope(user_id=target.id, scope_type="office", office_id="mbabane"))
    await db_session.commit()

    response = await client.get("/api/v1/users/search", params={"q": "Station Search"}, headers=headers)

    assert response.status_code == 200, response.text
    target_response = next(item for item in response.json()["users"] if item["id"] == str(target.id))
    assert target_response["station_ids"] == []
    assert target_response["stations"] == []


@pytest.mark.asyncio
async def test_logout(client: AsyncClient):
    await client.post(
        "/api/v1/auth/register",
        json={"email": "logoutuser@test.com", "password": "password123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "logoutuser@test.com", "password": "password123"},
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
    target_id = target.id
    target_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "password-target@test.com", "password": "oldpassword123"},
    )
    target_refresh_cookie = target_login.cookies["refresh_token"]
    db_session.expire_all()

    response = await client.post(
        f"/api/v1/users/{target_id}/reset-password",
        json={"new_password": "newpassword123"},
        headers=admin_headers,
    )
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "password-target@test.com", "password": "oldpassword123"},
    )
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "password-target@test.com", "password": "newpassword123"},
    )

    assert response.status_code == 204, response.text
    assert old_login.status_code == 401
    assert new_login.status_code == 200
    client.cookies.set("refresh_token", target_refresh_cookie)
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


@pytest.mark.asyncio
async def test_user_deactivation_revokes_refresh_sessions(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session, "deactivate-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={"email": "deactivate-target@test.com", "password": "password123"},
    )
    target_result = await db_session.execute(select(User).where(User.email == "deactivate-target@test.com"))
    target = target_result.scalar_one()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": target.email, "password": "password123"},
    )
    refresh_cookie = login.cookies["refresh_token"]

    assert (await client.delete(f"/api/v1/users/{target.id}", headers=admin_headers)).status_code == 204
    client.cookies.set("refresh_token", refresh_cookie)
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


@pytest.mark.asyncio
async def test_patch_deactivation_sessions_stay_invalid_after_reactivation(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session, "patch-deactivate-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={"email": "patch-deactivate-target@test.com", "password": "password123"},
    )
    target = (await db_session.execute(
        select(User).where(User.email == "patch-deactivate-target@test.com")
    )).scalar_one()
    target_login = await client.post(
        "/api/v1/auth/login",
        json={"email": target.email, "password": "password123"},
    )
    old_access = target_login.json()["access_token"]
    old_refresh = target_login.cookies["refresh_token"]

    assert (await client.patch(
        f"/api/v1/users/{target.id}", json={"is_active": False}, headers=admin_headers,
    )).status_code == 200
    assert (await client.patch(
        f"/api/v1/users/{target.id}", json={"is_active": True}, headers=admin_headers,
    )).status_code == 200
    assert (await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access}"},
    )).status_code == 401
    client.cookies.clear()
    client.cookies.set("refresh_token", old_refresh, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


@pytest.mark.asyncio
async def test_role_removal_invalidates_access_and_refresh_sessions(client: AsyncClient, db_session):
    admin_headers = await make_system_administrator(client, db_session, "role-revoke-admin@test.com")
    await client.post(
        "/api/v1/auth/register",
        json={"email": "role-revoke-target@test.com", "password": "password123"},
    )
    target = (await db_session.execute(
        select(User).where(User.email == "role-revoke-target@test.com")
    )).scalar_one()
    assert (await client.post(
        f"/api/v1/rbac/users/{target.id}/roles",
        json={"role_slug": "data_capture_officer"},
        headers=admin_headers,
    )).status_code == 200
    target_login = await client.post(
        "/api/v1/auth/login",
        json={"email": target.email, "password": "password123"},
    )
    access = target_login.json()["access_token"]
    refresh = target_login.cookies["refresh_token"]

    assert (await client.delete(
        f"/api/v1/rbac/users/{target.id}/roles/data_capture_officer", headers=admin_headers,
    )).status_code == 204
    assert (await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"},
    )).status_code == 401
    client.cookies.clear()
    client.cookies.set("refresh_token", refresh, path="/api/v1/auth")
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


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
