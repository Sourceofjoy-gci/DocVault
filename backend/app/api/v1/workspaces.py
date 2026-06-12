"""Workspace API endpoints."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.models import User, Workspace, Folder
from app.services.permissions import can_access, list_accessible_workspaces, require_permission

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


VALID_TYPES = {"personal", "team", "department", "records", "archived"}


class CreateWorkspace(BaseModel):
    name: str
    type: str

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        if v not in VALID_TYPES:
            raise ValueError(f"type must be one of: {', '.join(sorted(VALID_TYPES))}")
        return v


class UpdateWorkspace(BaseModel):
    name: str | None = None


class WorkspaceResponse(BaseModel):
    id: str
    name: str
    type: str
    owner_id: str
    created_at: str
    is_deleted: bool | None = False

    model_config = {"from_attributes": True}


async def ensure_default_workspace(db: AsyncSession, user: User) -> Workspace:
    """Create a personal workspace for users who have no accessible workspace."""
    workspace = Workspace(
        name="My Workspace",
        type="personal",
        owner_id=user.id,
    )
    db.add(workspace)
    await db.commit()
    await db.refresh(workspace)
    return workspace


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    data: CreateWorkspace,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create a new workspace. Current user is assigned as owner."""
    workspace = Workspace(
        name=data.name,
        type=data.type,
        owner_id=user.id,
    )
    db.add(workspace)
    await db.commit()
    await db.refresh(workspace)
    return WorkspaceResponse(
        id=str(workspace.id),
        name=workspace.name,
        type=workspace.type,
        owner_id=str(workspace.owner_id),
        created_at=workspace.created_at.isoformat(),
        is_deleted=workspace.is_deleted,
    )


@router.get("", response_model=list[WorkspaceResponse])
async def list_workspaces(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all workspaces the current user has access to (i.e., owns or is a member of)."""
    workspaces = await list_accessible_workspaces(db, user)
    if not workspaces:
        workspaces = [await ensure_default_workspace(db, user)]
    return [
        WorkspaceResponse(
            id=str(ws.id),
            name=ws.name,
            type=ws.type,
            owner_id=str(ws.owner_id),
            created_at=ws.created_at.isoformat(),
            is_deleted=ws.is_deleted,
        )
        for ws in workspaces
    ]


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Get workspace details by ID."""
    await require_permission(db, user, "workspace", workspace_id, "viewer")
    result = await db.execute(
        select(Workspace).where(
            and_(
                Workspace.id == workspace_id,
                Workspace.is_deleted == False,  # noqa: E712
            )
        )
    )
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    return WorkspaceResponse(
        id=str(workspace.id),
        name=workspace.name,
        type=workspace.type,
        owner_id=str(workspace.owner_id),
        created_at=workspace.created_at.isoformat(),
        is_deleted=workspace.is_deleted,
    )


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: uuid.UUID,
    data: UpdateWorkspace,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Update workspace name. Owner or admin only."""
    result = await db.execute(
        select(Workspace).where(
            and_(
                Workspace.id == workspace_id,
                Workspace.is_deleted == False,  # noqa: E712
            )
        )
    )
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    if workspace.owner_id != user.id and user.role != "admin":
        if not await can_access(db, user, "workspace", workspace_id, "viewer"):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only owner or admin can update workspace")
        await require_permission(db, user, "workspace", workspace_id, "manager")
    if data.name is not None:
        workspace.name = data.name
    await db.commit()
    await db.refresh(workspace)
    return WorkspaceResponse(
        id=str(workspace.id),
        name=workspace.name,
        type=workspace.type,
        owner_id=str(workspace.owner_id),
        created_at=workspace.created_at.isoformat(),
        is_deleted=workspace.is_deleted,
    )


@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Soft-delete a workspace. Admin only. Fails if workspace contains files."""
    result = await db.execute(
        select(Workspace).where(
            and_(
                Workspace.id == workspace_id,
                Workspace.is_deleted == False,  # noqa: E712
            )
        )
    )
    workspace = result.scalar_one_or_none()
    if not workspace:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admin can delete workspace")
    # Check for files inside the workspace
    folder_result = await db.execute(
        select(Folder).where(
            and_(
                Folder.workspace_id == workspace_id,
                Folder.is_deleted == False,  # noqa: E712
            )
        ).limit(1)
    )
    if folder_result.scalar_one_or_none():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cannot delete workspace that contains folders",
        )
    workspace.is_deleted = True
    workspace.deleted_at = datetime.utcnow()
    await db.commit()
    return {"message": "Workspace deleted successfully"}
