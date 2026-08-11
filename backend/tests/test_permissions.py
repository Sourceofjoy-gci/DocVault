"""Permission and sharing API tests."""

import io
import uuid
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import User
from app.services import permissions, rbac

async def register_and_login(
    client: AsyncClient,
    email: str,
    password: str = "password123",
) -> tuple[dict, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": email.split("@")[0]},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me_resp = await client.get("/api/v1/auth/me", headers=headers)
    return headers, me_resp.json()["id"]


async def make_system_administrator(client: AsyncClient, db_session, email: str) -> tuple[dict, str]:
    headers, user_id = await register_and_login(client, email)
    result = await db_session.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=user.id,
        role_slug="system_administrator",
        assigned_by=user.id,
    )
    await db_session.commit()
    return headers, user_id


async def create_workspace(client: AsyncClient, headers: dict, name: str) -> str:
    response = await client.post(
        "/api/v1/workspaces",
        json={"name": name, "type": "personal"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, workspace_id: str, name: str) -> str:
    response = await client.post(
        "/api/v1/folders",
        json={"name": name, "workspace_id": workspace_id},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def upload_text_file(
    client: AsyncClient,
    headers: dict,
    folder_id: str,
    name: str,
    body: bytes,
) -> str:
    response = await client.post(
        "/api/v1/files/upload",
        files={"file": (name, io.BytesIO(body), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def grant_user_permission(
    client: AsyncClient,
    headers: dict,
    user_id: str,
    resource_type: str,
    resource_id: str,
    permission_level: str,
) -> dict:
    response = await client.post(
        "/api/v1/permissions",
        json={
            "subject_type": "user",
            "subject_id": user_id,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "permission_level": permission_level,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


class MockMinIOClient:
    def __init__(self):
        self._storage: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        self._storage[Key] = Body.read()
        return MagicMock()

    def get_object(self, Bucket, Key):
        data = self._storage.get(Key, b"")
        return {"Body": io.BytesIO(data)}

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"http://minio.mock/{Params['Key']}?expires={ExpiresIn}"


@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return mock_client


@pytest.mark.asyncio
async def test_workspace_owner_can_read_workspace(client: AsyncClient):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-read@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Owner readable")

    response = await client.get(f"/api/v1/workspaces/{workspace_id}", headers=owner_headers)

    assert response.status_code == 200
    assert response.json()["id"] == workspace_id


@pytest.mark.asyncio
async def test_non_member_cannot_read_workspace(client: AsyncClient):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-hidden@test.com")
    other_headers, _other_id = await register_and_login(client, "perm-other-hidden@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Hidden workspace")

    response = await client.get(f"/api/v1/workspaces/{workspace_id}", headers=other_headers)

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_owner_can_grant_file_access_and_recipient_can_read_info(
    client: AsyncClient,
    mock_minio,
):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-grant@test.com")
    recipient_headers, recipient_id = await register_and_login(client, "perm-recipient-grant@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Grant workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Grant folder")
    file_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "grant-visible.txt",
        b"file permission fixture",
    )

    grant = await grant_user_permission(
        client,
        owner_headers,
        recipient_id,
        "file",
        file_id,
        "viewer",
    )
    info_response = await client.get(f"/api/v1/files/{file_id}/info", headers=recipient_headers)

    assert grant["permission_level"] == "viewer"
    assert info_response.status_code == 200
    assert info_response.json()["id"] == file_id


@pytest.mark.asyncio
async def test_authenticated_user_can_search_share_recipients(client: AsyncClient):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-user-search@test.com")
    _recipient_headers, recipient_id = await register_and_login(client, "perm-recipient-user-search@test.com")

    response = await client.get(
        "/api/v1/users/search",
        params={"q": "recipient-user-search"},
        headers=owner_headers,
    )

    assert response.status_code == 200
    data = response.json()
    ids = {user["id"] for user in data["users"]}
    assert recipient_id in ids


@pytest.mark.asyncio
async def test_owner_can_grant_group_file_access_and_member_can_read_info(
    client: AsyncClient,
    mock_minio,
):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-group-grant@test.com")
    recipient_headers, recipient_id = await register_and_login(client, "perm-recipient-group-grant@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Group grant workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Group grant folder")
    file_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "group-visible.txt",
        b"group permission fixture",
    )

    group_resp = await client.post(
        "/api/v1/permissions/groups",
        json={"name": "Reviewers"},
        headers=owner_headers,
    )
    assert group_resp.status_code == 201
    group_id = group_resp.json()["id"]
    member_resp = await client.post(
        f"/api/v1/permissions/groups/{group_id}/members",
        json={"user_id": recipient_id},
        headers=owner_headers,
    )
    assert member_resp.status_code == 201

    grant_resp = await client.post(
        "/api/v1/permissions",
        json={
            "subject_type": "group",
            "subject_id": group_id,
            "resource_type": "file",
            "resource_id": file_id,
            "permission_level": "viewer",
        },
        headers=owner_headers,
    )
    info_response = await client.get(f"/api/v1/files/{file_id}/info", headers=recipient_headers)

    assert grant_resp.status_code == 201
    assert grant_resp.json()["subject_type"] == "group"
    assert info_response.status_code == 200
    assert info_response.json()["id"] == file_id


@pytest.mark.asyncio
async def test_authenticated_user_can_list_groups_for_share_dialog(client: AsyncClient):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-group-list@test.com")
    create_resp = await client.post(
        "/api/v1/permissions/groups",
        json={"name": "Share Reviewers"},
        headers=owner_headers,
    )
    assert create_resp.status_code == 201

    list_resp = await client.get("/api/v1/permissions/groups", headers=owner_headers)

    assert list_resp.status_code == 200
    names = {group["name"] for group in list_resp.json()}
    assert "Share Reviewers" in names


@pytest.mark.asyncio
async def test_group_management_lists_removes_members_and_deletes_group(client: AsyncClient):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-group-manage@test.com")
    _member_headers, member_id = await register_and_login(client, "perm-member-group-manage@test.com")
    group_resp = await client.post(
        "/api/v1/permissions/groups",
        json={"name": "Managed Group"},
        headers=owner_headers,
    )
    group_id = group_resp.json()["id"]
    await client.post(
        f"/api/v1/permissions/groups/{group_id}/members",
        json={"user_id": member_id},
        headers=owner_headers,
    )

    members_resp = await client.get(f"/api/v1/permissions/groups/{group_id}/members", headers=owner_headers)
    remove_resp = await client.delete(
        f"/api/v1/permissions/groups/{group_id}/members/{member_id}",
        headers=owner_headers,
    )
    after_remove_resp = await client.get(f"/api/v1/permissions/groups/{group_id}/members", headers=owner_headers)
    delete_resp = await client.delete(f"/api/v1/permissions/groups/{group_id}", headers=owner_headers)
    list_resp = await client.get("/api/v1/permissions/groups", headers=owner_headers)

    assert members_resp.status_code == 200
    assert [member["user_id"] for member in members_resp.json()] == [member_id]
    assert remove_resp.status_code == 204
    assert after_remove_resp.status_code == 200
    assert after_remove_resp.json() == []
    assert delete_resp.status_code == 204
    assert all(group["id"] != group_id for group in list_resp.json())


@pytest.mark.asyncio
async def test_owner_can_update_and_revoke_permission(client: AsyncClient, mock_minio):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-update@test.com")
    recipient_headers, recipient_id = await register_and_login(client, "perm-recipient-update@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Update permission workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Update permission folder")
    file_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "update-visible.txt",
        b"update permission fixture",
    )

    first_grant = await grant_user_permission(
        client,
        owner_headers,
        recipient_id,
        "file",
        file_id,
        "viewer",
    )
    updated = await grant_user_permission(
        client,
        owner_headers,
        recipient_id,
        "file",
        file_id,
        "editor",
    )
    list_response = await client.get(f"/api/v1/permissions/file/{file_id}", headers=owner_headers)
    delete_response = await client.delete(
        f"/api/v1/permissions/{updated['id']}",
        headers=owner_headers,
    )
    after_revoke = await client.get(f"/api/v1/files/{file_id}/info", headers=recipient_headers)

    assert updated["id"] == first_grant["id"]
    assert updated["permission_level"] == "editor"
    assert list_response.status_code == 200
    assert [item["permission_level"] for item in list_response.json()] == ["editor"]
    assert delete_response.status_code == 204
    assert after_revoke.status_code == 404


@pytest.mark.asyncio
async def test_search_only_returns_accessible_files(client: AsyncClient, mock_minio):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-search@test.com")
    recipient_headers, recipient_id = await register_and_login(client, "perm-recipient-search@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Search workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Search folder")
    private_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "private-report-unique.txt",
        b"private search fixture",
    )
    shared_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "shared-report-unique.txt",
        b"shared search fixture",
    )
    await grant_user_permission(client, owner_headers, recipient_id, "file", shared_id, "viewer")

    response = await client.get(
        "/api/v1/search",
        params={"q": "report-unique", "size": 20},
        headers=recipient_headers,
    )

    assert response.status_code == 200
    names = {item["name"] for item in response.json()["items"]}
    ids = {item["id"] for item in response.json()["items"]}
    assert "shared-report-unique.txt" in names
    assert shared_id in ids
    assert private_id not in ids
    assert "private-report-unique.txt" not in names


@pytest.mark.asyncio
async def test_system_administrator_discovers_documents_without_ordinary_resource_permission(
    client: AsyncClient,
    db_session,
    mock_minio,
):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-admin-bypass@test.com")
    admin_headers, admin_id = await make_system_administrator(
        client,
        db_session,
        "perm-system-admin-bypass@test.com",
    )
    workspace_id = await create_workspace(client, owner_headers, "Admin bypass workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Admin bypass folder")
    file_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "admin-visible.txt",
        b"admin bypass fixture",
    )

    workspace_response = await client.get("/api/v1/workspaces", headers=admin_headers)
    contents_response = await client.get(f"/api/v1/folders/{folder_id}/contents", headers=admin_headers)
    info_response = await client.get(f"/api/v1/files/{file_id}/info", headers=admin_headers)
    download_response = await client.get(f"/api/v1/files/{file_id}", headers=admin_headers)
    rename_response = await client.patch(
        f"/api/v1/files/{file_id}",
        json={"name": "renamed-by-admin.txt"},
        headers=admin_headers,
    )
    group = await client.post(
        "/api/v1/permissions/groups", json={"name": "Owner-only group"}, headers=owner_headers
    )
    groups_response = await client.get("/api/v1/permissions/groups", headers=admin_headers)
    add_self_response = await client.post(
        f"/api/v1/permissions/groups/{group.json()['id']}/members",
        json={"user_id": admin_id},
        headers=admin_headers,
    )
    workspace_update = await client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"name": "technical-admin-rename"},
        headers=admin_headers,
    )
    workspace_delete = await client.delete(
        f"/api/v1/workspaces/{workspace_id}", headers=admin_headers
    )
    global_metadata = await client.post(
        "/api/v1/metadata",
        json={"name": "Technical admin field", "field_type": "text", "is_required": False},
        headers=admin_headers,
    )
    global_retention = await client.post(
        "/api/v1/governance/retention",
        json={"name": "Technical admin retention", "retention_days": 30, "disposal_action": "review"},
        headers=admin_headers,
    )

    assert workspace_response.status_code == 200
    assert workspace_id in {workspace["id"] for workspace in workspace_response.json()}
    assert contents_response.status_code == 200
    assert [item["id"] for item in contents_response.json()["items"]] == [file_id]
    assert info_response.status_code == 200
    assert download_response.status_code in {403, 404}
    assert rename_response.status_code in {403, 404}
    assert group.json()["id"] not in {item["id"] for item in groups_response.json()}
    assert add_self_response.status_code == 403
    assert workspace_update.status_code == 403
    assert workspace_delete.status_code == 403
    assert global_metadata.status_code == 403
    assert global_retention.status_code == 403


@pytest.mark.asyncio
async def test_system_administrator_has_no_implicit_resource_permission(
    client: AsyncClient,
    db_session,
    mock_minio,
):
    owner_headers, _owner_id = await register_and_login(client, "perm-owner-level-source@test.com")
    _admin_headers, admin_id = await make_system_administrator(
        client,
        db_session,
        "perm-owner-level-admin@test.com",
    )
    workspace_id = await create_workspace(client, owner_headers, "Owner level workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Owner level folder")
    file_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "owner-level.txt",
        b"owner permission fixture",
    )
    result = await db_session.execute(select(User).where(User.id == uuid.UUID(admin_id)))
    admin = result.scalar_one()

    workspace_level = await permissions.get_effective_permission(
        db_session,
        admin,
        "workspace",
        uuid.UUID(workspace_id),
    )
    folder_level = await permissions.get_effective_permission(db_session, admin, "folder", uuid.UUID(folder_id))
    file_level = await permissions.get_effective_permission(db_session, admin, "file", uuid.UUID(file_id))

    assert workspace_level is None
    assert folder_level is None
    assert file_level is None


@pytest.mark.asyncio
async def test_shared_with_me_lists_explicit_grants(client: AsyncClient, mock_minio):
    owner_headers, owner_id = await register_and_login(client, "perm-owner-shared@test.com")
    recipient_headers, recipient_id = await register_and_login(client, "perm-recipient-shared@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Shared listing workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Shared listing folder")
    file_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "shared-listing.txt",
        b"shared with me fixture",
    )
    await grant_user_permission(client, owner_headers, recipient_id, "file", file_id, "viewer")

    response = await client.get("/api/v1/files/shared-with-me", headers=recipient_headers)

    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["resource_type"] == "file"
    assert items[0]["id"] == file_id
    assert items[0]["permission_level"] == "viewer"
    assert items[0]["shared_by"] == owner_id


@pytest.mark.asyncio
async def test_shared_with_me_lists_explicit_folder_grants_and_allows_navigation(
    client: AsyncClient,
    mock_minio,
):
    owner_headers, owner_id = await register_and_login(client, "perm-owner-shared-folder@test.com")
    recipient_headers, recipient_id = await register_and_login(client, "perm-recipient-shared-folder@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Shared folder workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Shared folder")
    file_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "folder-shared-file.txt",
        b"folder grant fixture",
    )
    await grant_user_permission(client, owner_headers, recipient_id, "folder", folder_id, "viewer")

    response = await client.get("/api/v1/files/shared-with-me", headers=recipient_headers)
    contents_response = await client.get(f"/api/v1/folders/{folder_id}/contents", headers=recipient_headers)
    file_info_response = await client.get(f"/api/v1/files/{file_id}/info", headers=recipient_headers)

    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["resource_type"] == "folder"
    assert items[0]["id"] == folder_id
    assert items[0]["name"] == "Shared folder"
    assert items[0]["permission_level"] == "viewer"
    assert items[0]["shared_by"] == owner_id
    assert contents_response.status_code == 200
    assert [item["id"] for item in contents_response.json()["items"]] == [file_id]
    assert file_info_response.status_code == 200


@pytest.mark.asyncio
async def test_shared_with_me_lists_group_folder_grants(
    client: AsyncClient,
    mock_minio,
):
    owner_headers, owner_id = await register_and_login(client, "perm-owner-shared-group-folder@test.com")
    recipient_headers, recipient_id = await register_and_login(client, "perm-recipient-shared-group-folder@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Shared group folder workspace")
    folder_id = await create_folder(client, owner_headers, workspace_id, "Shared group folder")
    file_id = await upload_text_file(
        client,
        owner_headers,
        folder_id,
        "group-folder-shared-file.txt",
        b"group folder grant fixture",
    )
    group_resp = await client.post(
        "/api/v1/permissions/groups",
        json={"name": "Folder Share Group"},
        headers=owner_headers,
    )
    assert group_resp.status_code == 201
    group_id = group_resp.json()["id"]
    member_resp = await client.post(
        f"/api/v1/permissions/groups/{group_id}/members",
        json={"user_id": recipient_id},
        headers=owner_headers,
    )
    assert member_resp.status_code == 201
    grant_resp = await client.post(
        "/api/v1/permissions",
        json={
            "subject_type": "group",
            "subject_id": group_id,
            "resource_type": "folder",
            "resource_id": folder_id,
            "permission_level": "viewer",
        },
        headers=owner_headers,
    )
    assert grant_resp.status_code == 201

    response = await client.get("/api/v1/files/shared-with-me", headers=recipient_headers)
    contents_response = await client.get(f"/api/v1/folders/{folder_id}/contents", headers=recipient_headers)

    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["resource_type"] == "folder"
    assert items[0]["id"] == folder_id
    assert items[0]["name"] == "Shared group folder"
    assert items[0]["permission_level"] == "viewer"
    assert items[0]["shared_by"] == owner_id
    assert contents_response.status_code == 200
    assert [item["id"] for item in contents_response.json()["items"]] == [file_id]
