# Phase 4: Workspace & Folder API Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement workspace and folder CRUD with full hierarchy support, breadcrumb path resolution, and circular reference detection.

**Architecture:** Async SQLAlchemy 2.0 with FastAPI. Workspaces own folders via workspace_id FK. Folders self-refer via parent_id for hierarchy. Breadcrumbs resolved iteratively (walk parent_id chain to root, reverse). Circular reference checked by querying all descendants of source folder before move.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 async, Pydantic v2, pytest, httpx

---

## File Structure

| File | Purpose |
|------|---------|
| `backend/app/schemas/workspace.py` | Pydantic schemas for workspace request/response |
| `backend/app/schemas/folder.py` | Pydantic schemas for folder request/response |
| `backend/app/api/v1/workspaces.py` | Workspace CRUD endpoints |
| `backend/app/api/v1/folders.py` | Folder CRUD + breadcrumb + move + trash endpoints |
| `backend/app/api/v1/__init__.py` | Add new routers to the API v1 router |
| `backend/tests/test_workspace.py` | Workspace API tests |
| `backend/tests/test_folder.py` | Folder API tests |
| `backend/tests/conftest.py` | Add workspace + folder tables to test Base |

---

## Task 1: Test Schemas & Fixtures

**Files:**
- Modify: `docuvault/backend/tests/conftest.py:18-40`

- [ ] **Step 1: Add Workspace and Folder to test Base**

After the `User` class definition in `conftest.py`, add:

```python
class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    type: Mapped[str] = mapped_column(default="personal")
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class Folder(Base):
    __tablename__ = "folders"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("folders.id"), nullable=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"))
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
```

- [ ] **Step 2: Override workspace and folder models in app.models**

Add to `conftest.py` after the class definitions:

```python
import app.models
app.models.Workspace = Workspace
app.models.Folder = Folder
app.models.__dict__["Workspace"] = Workspace
app.models.__dict__["Folder"] = Folder
```

- [ ] **Step 3: Add auth fixtures to conftest.py**

Add at the end of `conftest.py`:

```python
@pytest.fixture
def auth_headers(client: AsyncClient) -> dict:
    """Return auth headers for a registered test user."""
    return {"Authorization": f"Bearer test-token"}
```

Actually, looking at the existing test pattern in `test_auth.py`, authentication is handled by registering and logging in each time. I will use the same pattern in the new tests.

---

## Task 2: Workspace Schemas

**Files:**
- Create: `docuvault/backend/app/schemas/workspace.py`

- [ ] **Step 1: Create workspace schemas**

```python
"""Pydantic schemas for workspace."""

from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, field_validator


class WorkspaceCreate(BaseModel):
    name: str
    type: str = "personal"

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Workspace name cannot be empty")
        return v.strip()

    @field_validator("type")
    @classmethod
    def type_valid(cls, v: str) -> str:
        valid = {"personal", "team", "department", "records", "archived"}
        if v not in valid:
            raise ValueError(f"Type must be one of: {', '.join(valid)}")
        return v


class WorkspaceUpdate(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Workspace name cannot be empty")
        return v.strip()


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    type: str
    owner_id: UUID
    created_at: datetime


class WorkspaceListResponse(BaseModel):
    workspaces: list[WorkspaceResponse]
```

---

## Task 3: Folder Schemas

**Files:**
- Create: `docuvault/backend/app/schemas/folder.py`

- [ ] **Step 1: Create folder schemas**

```python
"""Pydantic schemas for folder."""

from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, field_validator
from typing import Optional


class FolderCreate(BaseModel):
    name: str
    workspace_id: UUID
    parent_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Folder name cannot be empty")
        if "/" in v or "\\" in v:
            raise ValueError("Folder name cannot contain / or \\")
        return v.strip()


class FolderUpdate(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Folder name cannot be empty")
        if "/" in v or "\\" in v:
            raise ValueError("Folder name cannot contain / or \\")
        return v.strip()


class FolderMove(BaseModel):
    new_parent_id: UUID | None = None  # None = move to root


class FolderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    parent_id: UUID | None
    workspace_id: UUID
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime
    is_deleted: bool
    deleted_at: datetime | None


class BreadcrumbItem(BaseModel):
    id: UUID
    name: str


class FolderContentsResponse(BaseModel):
    folders: list[FolderResponse]
    total_folders: int
    page: int
    page_size: int


class FolderTreeResponse(BaseModel):
    id: UUID
    name: str
    children: list["FolderTreeResponse"] = []


class TrashItem(BaseModel):
    id: UUID
    name: str
    type: str  # "folder" or "file"
    deleted_at: datetime | None
```

---

## Task 4: Workspace API

**Files:**
- Create: `docuvault/backend/app/api/v1/workspaces.py`

- [ ] **Step 1: Write the workspace router**

```python
"""Workspace API endpoints."""

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.models import User, Workspace
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceUpdate,
    WorkspaceResponse,
    WorkspaceListResponse,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    data: WorkspaceCreate,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new workspace. Current user becomes owner."""
    workspace = Workspace(
        name=data.name,
        type=data.type,
        owner_id=user.id,
    )
    db.add(workspace)
    await db.commit()
    await db.refresh(workspace)
    return workspace


@router.get("", response_model=WorkspaceListResponse)
async def list_workspaces(
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List all workspaces the current user owns or has access to."""
    result = await db.execute(
        select(Workspace)
        .where(Workspace.owner_id == user.id)
        .order_by(Workspace.created_at.desc())
    )
    workspaces = result.scalars().all()
    return WorkspaceListResponse(
        workspaces=[WorkspaceResponse.model_validate(w) for w in workspaces]
    )


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get workspace details by ID."""
    result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    return workspace


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: UUID,
    data: WorkspaceUpdate,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Update workspace name. Owner or admin only."""
    result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    if workspace.owner_id != user.id and user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not authorized")
    workspace.name = data.name
    await db.commit()
    await db.refresh(workspace)
    return workspace


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workspace(
    workspace_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete workspace. Admin only."""
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")

    result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")

    # Check for files inside workspace
    from app.models import Folder
    folder_result = await db.execute(
        select(func.count(Folder.id)).where(
            Folder.workspace_id == workspace_id,
            Folder.is_deleted == False,  # noqa: E712
        )
    )
    folder_count = folder_result.scalar_one()
    if folder_count > 0:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Cannot delete workspace with {folder_count} folder(s) inside",
        )

    workspace.is_deleted = True  # type: ignore — add is_deleted to Workspace model
    await db.commit()
```

- [ ] **Step 2: Register workspace router**

Modify `docuvault/backend/app/api/v1/__init__.py`:

```python
"""API v1 router."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.users import router as users_router
from app.api.v1.workspaces import router as workspaces_router
from app.api.v1.folders import router as folders_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(workspaces_router)
router.include_router(folders_router)
```

**Note:** The `delete_workspace` endpoint references `workspace.is_deleted` — but the `Workspace` model does not have an `is_deleted` field. The model needs to be updated first. See Task 6.

---

## Task 5: Folder API

**Files:**
- Create: `docuvault/backend/app/api/v1/folders.py`

- [ ] **Step 1: Write the folder router with breadcrumb and move logic**

```python
"""Folder API endpoints."""

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
import datetime

from app.api.deps import get_db, get_current_active_user
from app.models import User, Folder
from app.schemas.folder import (
    FolderCreate,
    FolderUpdate,
    FolderMove,
    FolderResponse,
    FolderContentsResponse,
    BreadcrumbItem,
)

router = APIRouter(prefix="/folders", tags=["folders"])


# --- Internal helpers ---

async def _get_folder_or_404(db: AsyncSession, folder_id: UUID) -> Folder:
    result = await db.execute(select(Folder).where(Folder.id == folder_id))
    folder = result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")
    return folder


async def _get_all_descendant_ids(db: AsyncSession, folder_id: UUID) -> set[UUID]:
    """Return IDs of folder and all its recursive children."""
    descendant_ids = {folder_id}
    to_visit = [folder_id]
    while to_visit:
        current_id = to_visit.pop()
        result = await db.execute(
            select(Folder.id).where(Folder.parent_id == current_id)
        )
        children_ids = set(result.scalars().all())
        new_ids = children_ids - descendant_ids
        descendant_ids.update(new_ids)
        to_visit.extend(new_ids)
    return descendant_ids


async def _resolve_breadcrumb(db: AsyncSession, folder: Folder) -> list[BreadcrumbItem]:
    """Walk parent_id chain to root, return root-first list."""
    path: list[BreadcrumbItem] = []
    current: Folder | None = folder
    while current is not None:
        path.append(BreadcrumbItem(id=current.id, name=current.name))
        if current.parent_id is None:
            break
        result = await db.execute(select(Folder).where(Folder.id == current.parent_id))
        current = result.scalar_one_or_none()
    path.reverse()
    return path


# --- Endpoints ---

@router.post("", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
async def create_folder(
    data: FolderCreate,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new folder."""
    # Validate parent belongs to same workspace
    if data.parent_id:
        parent_result = await db.execute(
            select(Folder).where(Folder.id == data.parent_id)
        )
        parent = parent_result.scalar_one_or_none()
        if not parent:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Parent folder not found")
        if parent.workspace_id != data.workspace_id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Parent folder must be in the same workspace",
            )

    folder = Folder(
        name=data.name,
        workspace_id=data.workspace_id,
        parent_id=data.parent_id,
        created_by_id=user.id,
    )
    db.add(folder)
    await db.commit()
    await db.refresh(folder)
    return folder


@router.get("/{folder_id}", response_model=FolderResponse)
async def get_folder(
    folder_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get folder details."""
    folder = await _get_folder_or_404(db, folder_id)
    return folder


@router.get("/{folder_id}/contents", response_model=FolderContentsResponse)
async def get_folder_contents(
    folder_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List immediate children folders + files in folder (paginated)."""
    await _get_folder_or_404(db, folder_id)

    # Count folders
    count_result = await db.execute(
        select(Folder.id).where(
            and_(Folder.parent_id == folder_id, Folder.is_deleted == False)  # noqa: E712
        )
    )
    total_folders = len(count_result.scalars().all())

    # Paginate folders
    offset = (page - 1) * page_size
    result = await db.execute(
        select(Folder)
        .where(and_(Folder.parent_id == folder_id, Folder.is_deleted == False))  # noqa: E712
        .order_by(Folder.name)
        .offset(offset)
        .limit(page_size)
    )
    folders = result.scalars().all()

    return FolderContentsResponse(
        folders=[FolderResponse.model_validate(f) for f in folders],
        total_folders=total_folders,
        page=page,
        page_size=page_size,
    )


@router.get("/{folder_id}/tree")
async def get_folder_tree(
    folder_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Full recursive tree below this folder (simple recursive CTE as iterative)."""
    from app.schemas.folder import FolderTreeResponse

    await _get_folder_or_404(db, folder_id)

    async def build_tree(parent_id: UUID) -> list[dict]:
        result = await db.execute(
            select(Folder).where(
                and_(Folder.parent_id == parent_id, Folder.is_deleted == False)  # noqa: E712
            )
        )
        children = result.scalars().all()
        items = []
        for child in children:
            child_tree = await build_tree(child.id)
            items.append({
                "id": child.id,
                "name": child.name,
                "children": child_tree,
            })
        return items

    tree = await build_tree(folder_id)
    return tree


@router.get("/{folder_id}/breadcrumb")
async def get_folder_breadcrumb(
    folder_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Resolve full path from root to this folder."""
    folder = await _get_folder_or_404(db, folder_id)
    breadcrumb = await _resolve_breadcrumb(db, folder)
    return breadcrumb


@router.patch("/{folder_id}", response_model=FolderResponse)
async def update_folder(
    folder_id: UUID,
    data: FolderUpdate,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Rename folder."""
    folder = await _get_folder_or_404(db, folder_id)
    folder.name = data.name
    await db.commit()
    await db.refresh(folder)
    return folder


@router.post("/{folder_id}/move", response_model=FolderResponse)
async def move_folder(
    folder_id: UUID,
    data: FolderMove,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Move folder to new parent. Detects circular references."""
    folder = await _get_folder_or_404(db, folder_id)

    # Cannot move to itself
    if data.new_parent_id == folder_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Cannot move folder to itself",
        )

    # If moving to root
    if data.new_parent_id is None:
        folder.parent_id = None
        await db.commit()
        await db.refresh(folder)
        return folder

    # Verify new parent exists
    new_parent = await _get_folder_or_404(db, data.new_parent_id)

    # Verify same workspace
    if new_parent.workspace_id != folder.workspace_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Cannot move folder to a different workspace",
        )

    # Circular reference check: ensure new_parent is not a descendant of folder
    descendant_ids = await _get_all_descendant_ids(db, folder_id)
    if data.new_parent_id in descendant_ids:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Cannot move folder to its own descendant (circular reference)",
        )

    folder.parent_id = data.new_parent_id
    await db.commit()
    await db.refresh(folder)
    return folder


@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_folder(
    folder_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Soft-delete folder (move to trash)."""
    folder = await _get_folder_or_404(db, folder_id)
    folder.is_deleted = True
    folder.deleted_at = datetime.datetime.utcnow()
    await db.commit()


@router.post("/{folder_id}/restore", response_model=FolderResponse)
async def restore_folder(
    folder_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Restore folder from trash. Also restores parent chain if parents were trashed."""
    folder = await _get_folder_or_404(db, folder_id)
    if not folder.is_deleted:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Folder is not deleted",
        )

    # Restore this folder
    folder.is_deleted = False
    folder.deleted_at = None

    # Walk up parent chain and restore any trashed ancestors
    async def restore_parents(f: Folder):
        if f.parent_id is None:
            return
        parent_result = await db.execute(select(Folder).where(Folder.id == f.parent_id))
        parent = parent_result.scalar_one_or_none()
        if parent and parent.is_deleted:
            parent.is_deleted = False
            parent.deleted_at = None
            await restore_parents(parent)

    await restore_parents(folder)
    await db.commit()
    await db.refresh(folder)
    return folder


@router.get("/{folder_id}/trash")
async def get_folder_trash(
    folder_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List all trashed items within this folder."""
    await _get_folder_or_404(db, folder_id)

    result = await db.execute(
        select(Folder).where(
            and_(Folder.parent_id == folder_id, Folder.is_deleted == True)  # noqa: E712
        )
    )
    trashed = result.scalars().all()
    from app.schemas.folder import TrashItem
    return [
        TrashItem(
            id=f.id,
            name=f.name,
            type="folder",
            deleted_at=f.deleted_at,
        )
        for f in trashed
    ]
```

---

## Task 6: Update Workspace Model

**Files:**
- Modify: `docuvault/backend/app/models/workspace.py:12-27`

- [ ] **Step 1: Add is_deleted and deleted_at to Workspace model**

Add after `created_at` in the `Workspace` class:

```python
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
```

And update the import to include `Boolean`:

```python
from sqlalchemy import String, DateTime, Boolean, ForeignKey
```

---

## Task 7: Workspace Tests

**Files:**
- Create: `docuvault/backend/tests/test_workspace.py`

- [ ] **Step 1: Write workspace tests**

```python
"""Workspace API tests."""

import pytest
from httpx import AsyncClient


async def _register_and_login(client: AsyncClient, email: str) -> str:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    resp = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    return resp.json()["access_token"]


@pytest.mark.asyncio
async def test_create_workspace(client: AsyncClient):
    """Create workspace, expect 201."""
    token = await _register_and_login(client, "wsuser@test.com")
    response = await client.post(
        "/api/v1/workspaces",
        json={"name": "My Workspace", "type": "team"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "My Workspace"
    assert data["type"] == "team"
    assert "id" in data


@pytest.mark.asyncio
async def test_list_workspaces(client: AsyncClient):
    """List workspaces for authenticated user."""
    token = await _register_and_login(client, "listws@test.com")
    await client.post(
        "/api/v1/workspaces",
        json={"name": "Workspace 1", "type": "personal"},
        headers={"Authorization": f"Bearer {token}"},
    )
    await client.post(
        "/api/v1/workspaces",
        json={"name": "Workspace 2", "type": "team"},
        headers={"Authorization": f"Bearer {token}"},
    )
    response = await client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["workspaces"]) == 2


@pytest.mark.asyncio
async def test_workspace_not_found(client: AsyncClient):
    """Expect 404 for non-existent workspace."""
    token = await _register_and_login(client, "notfound@test.com")
    response = await client.get(
        "/api/v1/workspaces/00000000-0000-0000-0000-000000000001",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_workspace_update_by_owner(client: AsyncClient):
    """Owner can update workspace name."""
    token = await _register_and_login(client, "owner@test.com")
    create_resp = await client.post(
        "/api/v1/workspaces",
        json={"name": "Old Name", "type": "personal"},
        headers={"Authorization": f"Bearer {token}"},
    )
    ws_id = create_resp.json()["id"]
    response = await client.patch(
        f"/api/v1/workspaces/{ws_id}",
        json={"name": "New Name"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "New Name"
```

---

## Task 8: Folder Tests

**Files:**
- Create: `docuvault/backend/tests/test_folder.py`

- [ ] **Step 1: Write folder tests**

```python
"""Folder API tests."""

import pytest
from httpx import AsyncClient


async def _create_workspace(client: AsyncClient, token: str, name: str = "Test Workspace") -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": name, "type": "personal"},
        headers={"Authorization": f"Bearer {token}"},
    )
    return resp.json()["id"]


async def _create_folder(client: AsyncClient, token: str, workspace_id: str, name: str, parent_id: str | None = None) -> dict:
    payload = {"name": name, "workspace_id": workspace_id}
    if parent_id:
        payload["parent_id"] = parent_id
    resp = await client.post(
        "/api/v1/folders",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    return resp.json()


@pytest.mark.asyncio
async def test_create_folder(client: AsyncClient):
    """Create folder at root level."""
    # Setup: register + login
    await client.post("/api/v1/auth/register", json={"email": "f1@test.com", "password": "password123"})
    login_resp = await client.post("/api/v1/auth/login", params={"email": "f1@test.com", "password": "password123"})
    token = login_resp.json()["access_token"]
    ws_id = await _create_workspace(client, token)

    folder = await _create_folder(client, token, ws_id, "Root Folder")
    assert folder["name"] == "Root Folder"
    assert folder["parent_id"] is None
    assert folder["workspace_id"] == ws_id


@pytest.mark.asyncio
async def test_create_nested_folder(client: AsyncClient):
    """Create folder with parent_id."""
    await client.post("/api/v1/auth/register", json={"email": "f2@test.com", "password": "password123"})
    login_resp = await client.post("/api/v1/auth/login", params={"email": "f2@test.com", "password": "password123"})
    token = login_resp.json()["access_token"]
    ws_id = await _create_workspace(client, token)

    parent = await _create_folder(client, token, ws_id, "Parent")
    child = await _create_folder(client, token, ws_id, "Child", parent["id"])

    assert child["name"] == "Child"
    assert child["parent_id"] == parent["id"]


@pytest.mark.asyncio
async def test_folder_breadcrumb(client: AsyncClient):
    """Create 3-level hierarchy, verify breadcrumb returns correct root-first path."""
    await client.post("/api/v1/auth/register", json={"email": "f3@test.com", "password": "password123"})
    login_resp = await client.post("/api/v1/auth/login", params={"email": "f3@test.com", "password": "password123"})
    token = login_resp.json()["access_token"]
    ws_id = await _create_workspace(client, token)

    level1 = await _create_folder(client, token, ws_id, "Level 1")
    level2 = await _create_folder(client, token, ws_id, "Level 2", level1["id"])
    level3 = await _create_folder(client, token, ws_id, "Level 3", level2["id"])

    resp = await client.get(
        f"/api/v1/folders/{level3['id']}/breadcrumb",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    breadcrumb = resp.json()
    assert len(breadcrumb) == 3
    assert breadcrumb[0]["name"] == "Level 1"
    assert breadcrumb[1]["name"] == "Level 2"
    assert breadcrumb[2]["name"] == "Level 3"


@pytest.mark.asyncio
async def test_move_folder(client: AsyncClient):
    """Move folder to new parent, verify new breadcrumb."""
    await client.post("/api/v1/auth/register", json={"email": "f4@test.com", "password": "password123"})
    login_resp = await client.post("/api/v1/auth/login", params={"email": "f4@test.com", "password": "password123"})
    token = login_resp.json()["access_token"]
    ws_id = await _create_workspace(client, token)

    folder_a = await _create_folder(client, token, ws_id, "A")
    folder_b = await _create_folder(client, token, ws_id, "B")
    child_of_a = await _create_folder(client, token, ws_id, "ChildOfA", folder_a["id"])

    # Move child_of_a under folder_b
    move_resp = await client.post(
        f"/api/v1/folders/{child_of_a['id']}/move",
        json={"new_parent_id": folder_b["id"]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert move_resp.status_code == 200

    # Check breadcrumb
    breadcrumb_resp = await client.get(
        f"/api/v1/folders/{child_of_a['id']}/breadcrumb",
        headers={"Authorization": f"Bearer {token}"},
    )
    breadcrumb = breadcrumb_resp.json()
    assert breadcrumb[0]["name"] == "B"
    assert breadcrumb[1]["name"] == "ChildOfA"


@pytest.mark.asyncio
async def test_move_folder_circular_ref(client: AsyncClient):
    """Moving A under its own descendant must fail 400."""
    await client.post("/api/v1/auth/register", json={"email": "f5@test.com", "password": "password123"})
    login_resp = await client.post("/api/v1/auth/login", params={"email": "f5@test.com", "password": "password123"})
    token = login_resp.json()["access_token"]
    ws_id = await _create_workspace(client, token)

    parent = await _create_folder(client, token, ws_id, "Parent")
    child = await _create_folder(client, token, ws_id, "Child", parent["id"])

    # Try to move parent under child (circular)
    resp = await client.post(
        f"/api/v1/folders/{parent['id']}/move",
        json={"new_parent_id": child["id"]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400
    assert "circular" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_delete_folder_to_trash(client: AsyncClient):
    """Soft-delete folder, verify is_deleted=True."""
    await client.post("/api/v1/auth/register", json={"email": "f6@test.com", "password": "password123"})
    login_resp = await client.post("/api/v1/auth/login", params={"email": "f6@test.com", "password": "password123"})
    token = login_resp.json()["access_token"]
    ws_id = await _create_workspace(client, token)

    folder = await _create_folder(client, token, ws_id, "ToDelete")
    delete_resp = await client.delete(
        f"/api/v1/folders/{folder['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert delete_resp.status_code == 204

    get_resp = await client.get(
        f"/api/v1/folders/{folder['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    # Soft-deleted folder may still be fetchable but marked deleted
    assert get_resp.json()["is_deleted"] is True


@pytest.mark.asyncio
async def test_restore_folder(client: AsyncClient):
    """Restore folder from trash."""
    await client.post("/api/v1/auth/register", json={"email": "f7@test.com", "password": "password123"})
    login_resp = await client.post("/api/v1/auth/login", params={"email": "f7@test.com", "password": "password123"})
    token = login_resp.json()["access_token"]
    ws_id = await _create_workspace(client, token)

    folder = await _create_folder(client, token, ws_id, "ToRestore")
    await client.delete(
        f"/api/v1/folders/{folder['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )

    restore_resp = await client.post(
        f"/api/v1/folders/{folder['id']}/restore",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert restore_resp.status_code == 200
    assert restore_resp.json()["is_deleted"] is False


@pytest.mark.asyncio
async def test_folder_contents_paginated(client: AsyncClient):
    """Verify pagination metadata in contents endpoint."""
    await client.post("/api/v1/auth/register", json={"email": "f8@test.com", "password": "password123"})
    login_resp = await client.post("/api/v1/auth/login", params={"email": "f8@test.com", "password": "password123"})
    token = login_resp.json()["access_token"]
    ws_id = await _create_workspace(client, token)

    parent = await _create_folder(client, token, ws_id, "Parent")
    for i in range(5):
        await _create_folder(client, token, ws_id, f"Child {i}", parent["id"])

    resp = await client.get(
        f"/api/v1/folders/{parent['id']}/contents",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_folders"] == 5
    assert len(data["folders"]) == 5
    assert data["page"] == 1
    assert data["page_size"] == 20
```

---

## Verification

After all tasks complete, run:

```bash
cd docuvault/backend
pytest tests/test_workspace.py tests/test_folder.py -v --tb=short && echo PASS
```

Expected: All tests pass with no errors.