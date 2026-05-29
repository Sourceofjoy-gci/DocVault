# Phase A Permission Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first DocuVault 3.0 hybrid slice: backend permission primitives, centralized access checks, internal sharing, shared-with-me data, and minimal frontend wiring.

**Architecture:** Add local groups, group membership, workspace membership, and explicit resource grants. Route all sensitive workspace, folder, file, search, metadata, tag, and governance behavior through `app/services/permissions.py`. Keep frontend changes narrow: expose shared-with-me using real API data and add client calls for sharing.

**Tech Stack:** FastAPI, SQLAlchemy 2 async ORM, Alembic, PostgreSQL/SQLite tests, React, TanStack Query, Axios, Docker Compose.

---

## File Structure

- Create `backend/app/models/group.py`: local group records.
- Create `backend/app/models/group_member.py`: user-to-group membership rows.
- Create `backend/app/models/workspace_member.py`: direct workspace membership rows.
- Create `backend/app/models/resource_permission.py`: explicit resource grants.
- Create `backend/app/services/__init__.py`: service package marker.
- Create `backend/app/services/permissions.py`: central permission level ranking and access checks.
- Create `backend/app/api/v1/permissions.py`: groups, group membership, grant, revoke, and list permission routes.
- Create `backend/alembic/versions/003_permission_foundation.py`: production schema migration.
- Create `backend/tests/test_permissions.py`: model/service/API permission behavior.
- Modify `backend/app/models/__init__.py`: export new models.
- Modify `backend/app/models/user.py`: add relationships for groups/memberships/permissions.
- Modify `backend/app/models/workspace.py`: add relationships for memberships.
- Modify `backend/app/api/v1/__init__.py`: include permissions router.
- Modify `backend/app/api/v1/workspaces.py`: membership-aware list/get/update/delete.
- Modify `backend/app/api/v1/folders.py`: permission checks for create/list/read/update/move/delete/restore/trash.
- Modify `backend/app/api/v1/files.py`: permission checks and shared-with-me route.
- Modify `backend/app/api/v1/search.py`: permission-filter search results.
- Modify `backend/app/api/v1/metadata.py`: permission checks for fields and file metadata.
- Modify `backend/app/api/v1/tags.py`: permission checks for file tag operations.
- Modify `backend/app/api/v1/governance.py`: permission checks for retention and legal hold operations.
- Modify `backend/tests/conftest.py`: add SQLite test tables and patch app model bindings.
- Modify `frontend/src/types/index.ts`: add permission/group/shared file types.
- Modify `frontend/src/api/client.ts`: add permissions API and typed shared-with-me call.
- Modify `frontend/src/pages/SharedWithMe.tsx`: use real shared-with-me response.

## Permission Semantics

Permission levels rank from least to greatest:

```python
PERMISSION_RANK = {
    "viewer": 10,
    "commenter": 20,
    "downloader": 30,
    "contributor": 40,
    "editor": 50,
    "manager": 60,
    "owner": 70,
}
```

Access requirements:

- View/preview/list: `viewer`
- Comment: `commenter`
- Download: `downloader`
- Upload into a folder: `contributor`
- Rename/move/metadata/tag/update/restore/delete: `editor`
- Share/manage workspace membership/permission grants: `manager`
- Workspace owner and admins receive `owner`.

Inheritance:

- Workspace grants apply to all folders and files in that workspace.
- Folder grants apply to that folder, descendant folders, and files below it.
- File grants apply only to that file.
- User grants and group grants both count. The highest effective permission wins.

## Task 1: RED Tests for Permission Foundation

**Files:**
- Create: `backend/tests/test_permissions.py`
- Modify: `backend/tests/conftest.py`

- [ ] **Step 1: Write failing service tests**

Add tests that describe the expected service API before the service exists:

```python
@pytest.mark.asyncio
async def test_workspace_owner_has_owner_permission(client: AsyncClient):
    headers = await get_auth_headers(client, "owner-perm@test.com")
    ws_id = await create_workspace(client, headers, "Owner Workspace")

    response = await client.get(f"/api/v1/workspaces/{ws_id}", headers=headers)

    assert response.status_code == 200
    assert response.json()["id"] == ws_id


@pytest.mark.asyncio
async def test_non_member_cannot_read_workspace(client: AsyncClient):
    owner_headers = await get_auth_headers(client, "private-owner@test.com")
    other_headers = await get_auth_headers(client, "private-other@test.com")
    ws_id = await create_workspace(client, owner_headers, "Private Workspace")

    response = await client.get(f"/api/v1/workspaces/{ws_id}", headers=other_headers)

    assert response.status_code == 404
```

- [ ] **Step 2: Write failing sharing tests**

```python
@pytest.mark.asyncio
async def test_owner_can_share_file_with_user_and_recipient_can_read(client: AsyncClient, mock_minio):
    owner_headers = await get_auth_headers(client, "share-owner@test.com")
    viewer_headers = await get_auth_headers(client, "share-viewer@test.com")
    viewer = await get_me(client, viewer_headers)
    ws_id = await create_workspace(client, owner_headers, "Share Workspace")
    folder_id = await create_folder(client, owner_headers, ws_id)
    file_id = await upload_text_file(client, owner_headers, folder_id, "shared.txt", b"shared")

    grant = await client.post(
        "/api/v1/permissions",
        headers=owner_headers,
        json={
            "resource_type": "file",
            "resource_id": file_id,
            "subject_type": "user",
            "subject_id": viewer["id"],
            "permission_level": "viewer",
        },
    )
    response = await client.get(f"/api/v1/files/{file_id}/info", headers=viewer_headers)

    assert grant.status_code == 201
    assert response.status_code == 200
    assert response.json()["name"] == "shared.txt"
```

- [ ] **Step 3: Write failing search and shared-with-me tests**

```python
@pytest.mark.asyncio
async def test_search_only_returns_accessible_files(client: AsyncClient, mock_minio):
    owner_headers = await get_auth_headers(client, "search-owner@test.com")
    viewer_headers = await get_auth_headers(client, "search-viewer@test.com")
    viewer = await get_me(client, viewer_headers)
    ws_id = await create_workspace(client, owner_headers, "Search Workspace")
    folder_id = await create_folder(client, owner_headers, ws_id)
    shared_id = await upload_text_file(client, owner_headers, folder_id, "shared-report.txt", b"shared")
    private_id = await upload_text_file(client, owner_headers, folder_id, "private-report.txt", b"private")
    await grant_user_permission(client, owner_headers, "file", shared_id, viewer["id"], "viewer")

    response = await client.get("/api/v1/search?q=report", headers=viewer_headers)
    names = {item["name"] for item in response.json()["items"]}

    assert response.status_code == 200
    assert "shared-report.txt" in names
    assert "private-report.txt" not in names


@pytest.mark.asyncio
async def test_shared_with_me_lists_explicit_file_grants(client: AsyncClient, mock_minio):
    owner_headers = await get_auth_headers(client, "swm-owner@test.com")
    viewer_headers = await get_auth_headers(client, "swm-viewer@test.com")
    viewer = await get_me(client, viewer_headers)
    ws_id = await create_workspace(client, owner_headers, "Shared Workspace")
    folder_id = await create_folder(client, owner_headers, ws_id)
    file_id = await upload_text_file(client, owner_headers, folder_id, "shared-with-me.txt", b"shared")
    await grant_user_permission(client, owner_headers, "file", file_id, viewer["id"], "viewer")

    response = await client.get("/api/v1/files/shared-with-me", headers=viewer_headers)
    names = {item["name"] for item in response.json()["items"]}

    assert response.status_code == 200
    assert "shared-with-me.txt" in names
```

- [ ] **Step 4: Run tests and verify RED**

Run:

```bash
docker compose exec -T api pytest tests/test_permissions.py -q
```

Expected: fails because `backend/app/api/v1/permissions.py` and `app.services.permissions` do not exist, or because the routes are not included.

## Task 2: Permission Models and Migration

**Files:**
- Create: `backend/app/models/group.py`
- Create: `backend/app/models/group_member.py`
- Create: `backend/app/models/workspace_member.py`
- Create: `backend/app/models/resource_permission.py`
- Create: `backend/alembic/versions/003_permission_foundation.py`
- Modify: `backend/app/models/__init__.py`
- Modify: `backend/app/models/user.py`
- Modify: `backend/app/models/workspace.py`
- Modify: `backend/tests/conftest.py`

- [ ] **Step 1: Add SQLAlchemy models**

Implement local groups, memberships, and resource permission grants using UUID primary keys, created timestamps, and unique constraints for duplicate prevention.

- [ ] **Step 2: Add Alembic migration**

Migration creates:

- `groups`
- `group_members`
- `workspace_members`
- `resource_permissions`

It also creates indexes on `(subject_type, subject_id)`, `(resource_type, resource_id)`, and workspace membership user/group IDs.

- [ ] **Step 3: Update test fixture models**

Add SQLite-compatible versions of the new models to `backend/tests/conftest.py`, patch `app.models`, and patch API modules that import these models directly.

- [ ] **Step 4: Run narrow tests**

Run:

```bash
docker compose exec -T api pytest tests/test_permissions.py -q
```

Expected: model import failures are gone; route/service tests still fail until tasks 3 and 4 are implemented.

## Task 3: Permission Service

**Files:**
- Create: `backend/app/services/__init__.py`
- Create: `backend/app/services/permissions.py`
- Test: `backend/tests/test_permissions.py`

- [ ] **Step 1: Implement permission level helpers**

Add:

- `normalize_permission_level(level: str) -> str`
- `permission_at_least(actual: str | None, required: str) -> bool`
- `best_permission(*levels: str | None) -> str | None`

- [ ] **Step 2: Implement resource resolution**

Add async helpers:

- `get_workspace_for_folder(db, folder_id)`
- `get_workspace_for_file(db, file_id)`
- `get_folder_ancestors(db, folder_id)`
- `get_group_ids_for_user(db, user_id)`

- [ ] **Step 3: Implement effective permission**

Add:

- `get_effective_permission(db, user, resource_type, resource_id)`
- `can_access(db, user, resource_type, resource_id, required_level)`
- `require_access(db, user, resource_type, resource_id, required_level, not_found_message)`

Return `owner` for admins and workspace owners.

- [ ] **Step 4: Implement shared resource helpers**

Add:

- `get_accessible_workspace_ids(db, user)`
- `filter_accessible_files(db, user, records)`
- `get_files_shared_with_user(db, user)`

- [ ] **Step 5: Run service tests**

Run:

```bash
docker compose exec -T api pytest tests/test_permissions.py -q
```

Expected: service-level tests pass; API route tests may still fail until task 4.

## Task 4: Internal Sharing API

**Files:**
- Create: `backend/app/api/v1/permissions.py`
- Modify: `backend/app/api/v1/__init__.py`
- Test: `backend/tests/test_permissions.py`

- [ ] **Step 1: Implement request/response schemas**

Schemas:

- `GroupCreate`
- `GroupResponse`
- `GroupMemberCreate`
- `ResourcePermissionCreate`
- `ResourcePermissionResponse`

- [ ] **Step 2: Implement group routes**

Routes:

- `POST /api/v1/permissions/groups`
- `GET /api/v1/permissions/groups`
- `POST /api/v1/permissions/groups/{group_id}/members`
- `DELETE /api/v1/permissions/groups/{group_id}/members/{user_id}`

Admins can manage any group. Non-admin users can create groups and manage groups they created.

- [ ] **Step 3: Implement permission grant/revoke/list routes**

Routes:

- `POST /api/v1/permissions`
- `GET /api/v1/permissions/{resource_type}/{resource_id}`
- `DELETE /api/v1/permissions/{permission_id}`

Grant/revoke/list require `manager` access to the target resource.

- [ ] **Step 4: Add audit events**

Write `permission_grant` and `permission_revoke` audit events directly through `AuditEntry` in the same DB transaction.

- [ ] **Step 5: Run permission tests**

Run:

```bash
docker compose exec -T api pytest tests/test_permissions.py -q
```

Expected: sharing route tests pass once endpoint enforcement is complete in task 5.

## Task 5: Endpoint Enforcement

**Files:**
- Modify: `backend/app/api/v1/workspaces.py`
- Modify: `backend/app/api/v1/folders.py`
- Modify: `backend/app/api/v1/files.py`
- Modify: `backend/app/api/v1/search.py`
- Modify: `backend/app/api/v1/metadata.py`
- Modify: `backend/app/api/v1/tags.py`
- Modify: `backend/app/api/v1/governance.py`
- Test: `backend/tests/test_permissions.py`

- [ ] **Step 1: Enforce workspace access**

Workspace list returns owned/member/explicitly accessible workspaces. Get requires `viewer`; update/delete require `manager` or admin.

- [ ] **Step 2: Enforce folder access**

Create requires `contributor` on workspace or parent folder. Read/tree/breadcrumb/contents/trash require `viewer`. Rename/move/delete/restore require `editor`.

- [ ] **Step 3: Enforce file access**

Upload requires `contributor` on destination folder. Info/preview/version list require `viewer`. Download requires `downloader`. Rename/move/delete/restore/version upload/restore require `editor`.

- [ ] **Step 4: Add shared-with-me route**

`GET /api/v1/files/shared-with-me` returns files explicitly shared to the user or through one of their groups, excluding files they uploaded themselves.

- [ ] **Step 5: Enforce search access**

OpenSearch and PostgreSQL search responses are filtered through `filter_accessible_files`. The PostgreSQL fallback must never return inaccessible file records.

- [ ] **Step 6: Enforce metadata/tag/governance access**

Metadata values and tags require file access. Metadata field and retention management require workspace manager or admin. Legal holds require manager/admin access to the file.

- [ ] **Step 7: Run backend tests**

Run:

```bash
docker compose exec -T api pytest tests/test_permissions.py -q
docker compose exec -T api pytest -q
```

Expected: all tests pass.

## Task 6: Minimal Frontend Wiring

**Files:**
- Modify: `frontend/src/types/index.ts`
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/pages/SharedWithMe.tsx`

- [ ] **Step 1: Add TypeScript types**

Add `PermissionLevel`, `ResourcePermission`, `Group`, and `SharedWithMeResponse` types.

- [ ] **Step 2: Add API client helpers**

Add:

- `permissionsApi.createGroup`
- `permissionsApi.listGroups`
- `permissionsApi.addGroupMember`
- `permissionsApi.grant`
- `permissionsApi.listForResource`
- `permissionsApi.revoke`
- `filesApi.sharedWithMe`

- [ ] **Step 3: Update SharedWithMe page**

Use `filesApi.sharedWithMe()` instead of raw `api.get('/api/v1/files/shared-with-me')`, and render permission level plus shared timestamp when present.

- [ ] **Step 4: Run frontend build**

Run:

```bash
npm.cmd run build
```

Expected: TypeScript and Vite build succeeds.

## Task 7: Final Verification

**Files:**
- No new implementation files.

- [ ] **Step 1: Rebuild Docker stack**

Run:

```bash
docker compose up -d --build --wait
```

Expected: all required services healthy, especially API.

- [ ] **Step 2: Run all backend tests**

Run:

```bash
docker compose exec -T api pytest -q
```

Expected: all tests pass.

- [ ] **Step 3: Run frontend build**

Run:

```bash
npm.cmd run build
```

Expected: TypeScript and Vite build succeeds.

- [ ] **Step 4: Run live API smoke**

Exercise register, login, create workspace, create folder, upload file, grant viewer permission to another user, shared-with-me, search filtering, denied private file access, and owner access.

- [ ] **Step 5: Review git diff**

Run:

```bash
git diff --stat
git diff -- backend/app backend/tests frontend/src docs/superpowers/plans/2026-05-29-phase-a-permission-foundation.md
```

Expected: diff is scoped to Phase A files and does not revert unrelated dirty worktree changes.
