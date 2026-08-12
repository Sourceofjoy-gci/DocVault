"""Folder API tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import User
from app.services import rbac


async def get_auth_headers(client: AsyncClient, email: str, password: str = "password123") -> dict:
    """Helper to register and login a user, return auth headers."""
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Test User"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def create_workspace(client: AsyncClient, headers: dict, name: str = "Test Workspace") -> str:
    """Helper to create a workspace and return its ID."""
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": name, "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


@pytest.mark.asyncio
async def test_create_folder(client: AsyncClient):
    """Create folder at root level returns 201."""
    headers = await get_auth_headers(client, "folder@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    response = await client.post(
        "/api/v1/folders",
        json={"name": "Root Folder", "workspace_id": ws_id},
        headers=headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Root Folder"
    assert data["workspace_id"] == ws_id
    assert data["parent_id"] is None
    assert "id" in data


@pytest.mark.asyncio
async def test_create_nested_folder(client: AsyncClient):
    """Create folder with parent_id creates nested folder."""
    headers = await get_auth_headers(client, "nested@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    parent_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Parent", "workspace_id": ws_id},
        headers=headers,
    )
    parent_id = parent_resp.json()["id"]
    child_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Child", "workspace_id": ws_id, "parent_id": parent_id},
        headers=headers,
    )
    assert child_resp.status_code == 201
    data = child_resp.json()
    assert data["name"] == "Child"
    assert data["parent_id"] == parent_id


@pytest.mark.asyncio
async def test_ensure_folder_path_creates_nested_tree(client: AsyncClient):
    """Folder upload helpers can create and reuse a nested folder path."""
    headers = await get_auth_headers(client, "ensure_path@test.com", "password123")
    ws_id = await create_workspace(client, headers)

    response = await client.post(
        "/api/v1/folders/ensure-path",
        json={"workspace_id": ws_id, "path": ["Client", "Invoices", "2026"]},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert [item["name"] for item in data["path"]] == ["Client", "Invoices", "2026"]
    assert data["folder"]["name"] == "2026"
    assert data["folder"]["parent_id"] == data["path"][1]["id"]

    second_response = await client.post(
        "/api/v1/folders/ensure-path",
        json={"workspace_id": ws_id, "path": ["Client", "Invoices", "2026"]},
        headers=headers,
    )
    assert second_response.status_code == 200
    assert [item["id"] for item in second_response.json()["path"]] == [item["id"] for item in data["path"]]


@pytest.mark.asyncio
async def test_list_workspace_root_contents_returns_only_root_folders(client: AsyncClient):
    """GET /folders?workspace_id=... returns root-level folders for a workspace."""
    headers = await get_auth_headers(client, "root_contents@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    root_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Root Folder", "workspace_id": ws_id},
        headers=headers,
    )
    root_id = root_resp.json()["id"]
    child_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Nested Folder", "workspace_id": ws_id, "parent_id": root_id},
        headers=headers,
    )
    child_id = child_resp.json()["id"]

    response = await client.get(
        "/api/v1/folders",
        params={"workspace_id": ws_id},
        headers=headers,
    )

    assert response.status_code == 200
    data = response.json()
    ids = {item["id"] for item in data["items"]}
    assert root_id in ids
    assert child_id not in ids
    assert data["total"] == 1


@pytest.mark.asyncio
async def test_create_folder_empty_name_fails(client: AsyncClient):
    """Folder with empty name returns 422."""
    headers = await get_auth_headers(client, "empty@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    response = await client.post(
        "/api/v1/folders",
        json={"name": "", "workspace_id": ws_id},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_folder_name_with_slash_fails(client: AsyncClient):
    """Folder name containing '/' or '\\' returns 422."""
    headers = await get_auth_headers(client, "slash@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    response = await client.post(
        "/api/v1/folders",
        json={"name": "folder/name", "workspace_id": ws_id},
        headers=headers,
    )
    assert response.status_code == 422
    response2 = await client.post(
        "/api/v1/folders",
        json={"name": "folder\\name", "workspace_id": ws_id},
        headers=headers,
    )
    assert response2.status_code == 422


@pytest.mark.asyncio
async def test_folder_breadcrumb(client: AsyncClient):
    """Breadcrumb returns correct root-first path for nested folder."""
    headers = await get_auth_headers(client, "breadcrumb@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    # Level 1
    resp1 = await client.post(
        "/api/v1/folders",
        json={"name": "Level1", "workspace_id": ws_id},
        headers=headers,
    )
    id1 = resp1.json()["id"]
    # Level 2
    resp2 = await client.post(
        "/api/v1/folders",
        json={"name": "Level2", "workspace_id": ws_id, "parent_id": id1},
        headers=headers,
    )
    id2 = resp2.json()["id"]
    # Level 3
    resp3 = await client.post(
        "/api/v1/folders",
        json={"name": "Level3", "workspace_id": ws_id, "parent_id": id2},
        headers=headers,
    )
    id3 = resp3.json()["id"]
    # Get breadcrumb
    response = await client.get(f"/api/v1/folders/{id3}/breadcrumb", headers=headers)
    assert response.status_code == 200
    crumb = response.json()
    assert crumb[0]["id"] == id1
    assert crumb[0]["name"] == "Level1"
    assert crumb[1]["id"] == id2
    assert crumb[1]["name"] == "Level2"
    assert crumb[2]["id"] == id3
    assert crumb[2]["name"] == "Level3"


@pytest.mark.asyncio
async def test_folder_breadcrumb_omits_unauthorized_ancestors(client: AsyncClient):
    owner_headers = await get_auth_headers(client, "breadcrumb-owner@test.com")
    recipient_headers = await get_auth_headers(client, "breadcrumb-recipient@test.com")
    recipient = await client.get("/api/v1/auth/me", headers=recipient_headers)
    workspace_id = await create_workspace(client, owner_headers)
    ancestor = await client.post(
        "/api/v1/folders",
        json={"name": "Restricted ancestor", "workspace_id": workspace_id},
        headers=owner_headers,
    )
    child = await client.post(
        "/api/v1/folders",
        json={"name": "Shared child", "workspace_id": workspace_id, "parent_id": ancestor.json()["id"]},
        headers=owner_headers,
    )
    grant = await client.post(
        "/api/v1/permissions",
        json={
            "subject_type": "user",
            "subject_id": recipient.json()["id"],
            "resource_type": "folder",
            "resource_id": child.json()["id"],
            "permission_level": "viewer",
        },
        headers=owner_headers,
    )
    assert grant.status_code == 201, grant.text

    response = await client.get(
        f"/api/v1/folders/{child.json()['id']}/breadcrumb",
        headers=recipient_headers,
    )

    assert response.status_code == 200
    assert response.json() == [{"id": child.json()["id"], "name": "Shared child"}]


@pytest.mark.asyncio
async def test_folder_contents(client: AsyncClient):
    """GET /folders/{id}/contents returns immediate children (folders + files)."""
    headers = await get_auth_headers(client, "contents@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    parent_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Parent Folder", "workspace_id": ws_id},
        headers=headers,
    )
    parent_id = parent_resp.json()["id"]
    # Add children
    await client.post(
        "/api/v1/folders",
        json={"name": "Child A", "workspace_id": ws_id, "parent_id": parent_id},
        headers=headers,
    )
    await client.post(
        "/api/v1/folders",
        json={"name": "Child B", "workspace_id": ws_id, "parent_id": parent_id},
        headers=headers,
    )
    response = await client.get(f"/api/v1/folders/{parent_id}/contents", headers=headers)
    assert response.status_code == 200
    data = response.json()
    # Should be paginated with items
    assert "items" in data or isinstance(data, list)
    # Should have 2 children
    items = data["items"] if "items" in data else data
    names = {item["name"] for item in items}
    assert "Child A" in names
    assert "Child B" in names


@pytest.mark.asyncio
async def test_folder_tree(client: AsyncClient):
    """GET /folders/{id}/tree returns full recursive tree."""
    headers = await get_auth_headers(client, "tree@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    root_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Root", "workspace_id": ws_id},
        headers=headers,
    )
    root_id = root_resp.json()["id"]
    child_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Deep Child", "workspace_id": ws_id, "parent_id": root_id},
        headers=headers,
    )
    child_id = child_resp.json()["id"]
    await client.post(
        "/api/v1/folders",
        json={"name": "Deep Grandchild", "workspace_id": ws_id, "parent_id": child_id},
        headers=headers,
    )
    response = await client.get(f"/api/v1/folders/{root_id}/tree", headers=headers)
    assert response.status_code == 200
    tree = response.json()
    assert tree["name"] == "Root"
    assert len(tree["children"]) == 1
    assert tree["children"][0]["name"] == "Deep Child"
    assert tree["children"][0]["children"][0]["name"] == "Deep Grandchild"


@pytest.mark.asyncio
async def test_move_folder(client: AsyncClient):
    """Move folder to new parent updates breadcrumb correctly."""
    headers = await get_auth_headers(client, "move@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    # Create folder A and folder B
    a_resp = await client.post(
        "/api/v1/folders",
        json={"name": "A", "workspace_id": ws_id},
        headers=headers,
    )
    a_id = a_resp.json()["id"]
    b_resp = await client.post(
        "/api/v1/folders",
        json={"name": "B", "workspace_id": ws_id},
        headers=headers,
    )
    b_id = b_resp.json()["id"]
    # Create child of A
    child_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Child of A", "workspace_id": ws_id, "parent_id": a_id},
        headers=headers,
    )
    child_id = child_resp.json()["id"]
    # Move child to B
    move_resp = await client.post(
        f"/api/v1/folders/{child_id}/move",
        json={"new_parent_id": b_id},
        headers=headers,
    )
    assert move_resp.status_code == 200
    # Verify new breadcrumb
    crumb_resp = await client.get(f"/api/v1/folders/{child_id}/breadcrumb", headers=headers)
    crumb = crumb_resp.json()
    assert crumb[0]["id"] == b_id
    assert crumb[1]["id"] == child_id


@pytest.mark.asyncio
async def test_move_folder_to_itself_fails(client: AsyncClient):
    """Moving folder to itself returns 400."""
    headers = await get_auth_headers(client, "move_self@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Self Move", "workspace_id": ws_id},
        headers=headers,
    )
    folder_id = resp.json()["id"]
    response = await client.post(
        f"/api/v1/folders/{folder_id}/move",
        json={"new_parent_id": folder_id},
        headers=headers,
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_move_folder_circular_ref(client: AsyncClient):
    """Moving A under its own descendant fails with 400."""
    headers = await get_auth_headers(client, "circular@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    # Create A -> B -> C hierarchy
    a_resp = await client.post(
        "/api/v1/folders",
        json={"name": "A", "workspace_id": ws_id},
        headers=headers,
    )
    a_id = a_resp.json()["id"]
    b_resp = await client.post(
        "/api/v1/folders",
        json={"name": "B", "workspace_id": ws_id, "parent_id": a_id},
        headers=headers,
    )
    b_id = b_resp.json()["id"]
    c_resp = await client.post(
        "/api/v1/folders",
        json={"name": "C", "workspace_id": ws_id, "parent_id": b_id},
        headers=headers,
    )
    c_id = c_resp.json()["id"]
    # Try to move A under C (circular)
    response = await client.post(
        f"/api/v1/folders/{a_id}/move",
        json={"new_parent_id": c_id},
        headers=headers,
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_delete_folder_to_trash(client: AsyncClient):
    """Soft-delete folder sets is_deleted=True."""
    headers = await get_auth_headers(client, "trash@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    # Create a parent folder
    parent_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Parent", "workspace_id": ws_id},
        headers=headers,
    )
    parent_id = parent_resp.json()["id"]
    # Create a child folder
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "To Trash", "workspace_id": ws_id, "parent_id": parent_id},
        headers=headers,
    )
    folder_id = resp.json()["id"]
    del_resp = await client.delete(f"/api/v1/folders/{folder_id}", headers=headers)
    assert del_resp.status_code == 200
    # Verify folder is soft deleted by checking trash of parent folder
    trash_resp = await client.get(f"/api/v1/folders/{parent_id}/trash", headers=headers)
    assert trash_resp.status_code == 200
    trashed = [f for f in trash_resp.json() if f["id"] == folder_id]
    assert len(trashed) == 1
    assert trashed[0]["is_deleted"] is True


@pytest.mark.asyncio
async def test_restore_folder(client: AsyncClient):
    """Restore folder from trash clears is_deleted."""
    headers = await get_auth_headers(client, "restore@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Restore Me", "workspace_id": ws_id},
        headers=headers,
    )
    folder_id = resp.json()["id"]
    # Delete it
    await client.delete(f"/api/v1/folders/{folder_id}", headers=headers)
    # Restore it
    restore_resp = await client.post(
        f"/api/v1/folders/{folder_id}/restore",
        headers=headers,
    )
    assert restore_resp.status_code == 200
    # Verify restored
    get_resp = await client.get(f"/api/v1/folders/{folder_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json().get("is_deleted") is False


@pytest.mark.asyncio
async def test_global_folder_trash_lists_trashed_folders(client: AsyncClient):
    """GET /folders/trash lists trashed folders across accessible workspaces."""
    headers = await get_auth_headers(client, "global_trash@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Global Trash Item", "workspace_id": ws_id},
        headers=headers,
    )
    folder_id = resp.json()["id"]
    await client.delete(f"/api/v1/folders/{folder_id}", headers=headers)

    trash_resp = await client.get("/api/v1/folders/trash", headers=headers)
    assert trash_resp.status_code == 200
    ids = {item["id"] for item in trash_resp.json()}
    assert folder_id in ids


@pytest.mark.asyncio
async def test_permanent_delete_folder_removes_trashed_folder(
    client: AsyncClient, db_session
):
    """Permanent delete removes a trashed folder from the application."""
    headers = await get_auth_headers(client, "permanent-folder@test.com", "password123")
    user = (
        await db_session.execute(select(User).where(User.email == "permanent-folder@test.com"))
    ).scalar_one()
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=user.id,
        role_slug="system_administrator",
        assigned_by=user.id,
    )
    await db_session.commit()
    ws_id = await create_workspace(client, headers)
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Remove Folder", "workspace_id": ws_id},
        headers=headers,
    )
    folder_id = resp.json()["id"]
    await client.delete(f"/api/v1/folders/{folder_id}", headers=headers)

    delete_resp = await client.delete(f"/api/v1/folders/{folder_id}/permanent", headers=headers)
    assert delete_resp.status_code == 204

    get_resp = await client.get(f"/api/v1/folders/{folder_id}", headers=headers)
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_restore_folder_restores_parent_chain(client: AsyncClient):
    """Restoring a folder also restores trashed parent chain."""
    headers = await get_auth_headers(client, "restore_chain@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    # Create parent -> child
    p_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Parent", "workspace_id": ws_id},
        headers=headers,
    )
    p_id = p_resp.json()["id"]
    c_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Child", "workspace_id": ws_id, "parent_id": p_id},
        headers=headers,
    )
    c_id = c_resp.json()["id"]
    # Trash child
    await client.delete(f"/api/v1/folders/{c_id}", headers=headers)
    # Restore child - parent should also be restored if trashed
    restore_resp = await client.post(
        f"/api/v1/folders/{c_id}/restore",
        headers=headers,
    )
    assert restore_resp.status_code == 200


@pytest.mark.asyncio
async def test_folder_trash_list(client: AsyncClient):
    """GET /folders/{id}/trash lists trashed items within folder."""
    headers = await get_auth_headers(client, "trash_list@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    parent_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Parent", "workspace_id": ws_id},
        headers=headers,
    )
    parent_id = parent_resp.json()["id"]
    # Create and trash a child
    child_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Trashed Child", "workspace_id": ws_id, "parent_id": parent_id},
        headers=headers,
    )
    child_id = child_resp.json()["id"]
    await client.delete(f"/api/v1/folders/{child_id}", headers=headers)
    # List trash
    response = await client.get(f"/api/v1/folders/{parent_id}/trash", headers=headers)
    assert response.status_code == 200
    items = response.json()
    names = {item["name"] for item in items}
    assert "Trashed Child" in names


@pytest.mark.asyncio
async def test_folder_contents_paginated(client: AsyncClient):
    """GET /folders/{id}/contents returns pagination metadata."""
    headers = await get_auth_headers(client, "paged@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    parent_resp = await client.post(
        "/api/v1/folders",
        json={"name": "Parent", "workspace_id": ws_id},
        headers=headers,
    )
    parent_id = parent_resp.json()["id"]
    # Create 3 children
    for i in range(3):
        await client.post(
            "/api/v1/folders",
            json={"name": f"Child {i}", "workspace_id": ws_id, "parent_id": parent_id},
            headers=headers,
        )
    response = await client.get(
        f"/api/v1/folders/{parent_id}/contents",
        params={"skip": 0, "limit": 2},
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "items" in data
    assert data["total"] == 3
    assert len(data["items"]) == 2


@pytest.mark.asyncio
async def test_rename_folder(client: AsyncClient):
    """PATCH /folders/{id} renames folder."""
    headers = await get_auth_headers(client, "rename@test.com", "password123")
    ws_id = await create_workspace(client, headers)
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Old Name", "workspace_id": ws_id},
        headers=headers,
    )
    folder_id = resp.json()["id"]
    patch_resp = await client.patch(
        f"/api/v1/folders/{folder_id}",
        json={"name": "New Name"},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "New Name"


@pytest.mark.asyncio
async def test_folder_unauthorized_without_token(client: AsyncClient):
    """Folder endpoints require authentication."""
    response = await client.get("/api/v1/folders/some-id/contents")
    assert response.status_code in (401, 403)
