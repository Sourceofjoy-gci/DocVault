"""Workspace API endpoints."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user, is_records_administrator
from app.models import User, Workspace, Folder, FileRecord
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
    owner_display_name: str | None = None
    owner_email: str | None = None
    created_at: str
    is_deleted: bool | None = False
    folder_count: int = 0
    file_count: int = 0
    storage_bytes: int = 0
    last_activity_at: str | None = None

    model_config = {"from_attributes": True}


def _workspace_response(
    workspace: Workspace,
    owner: User | None = None,
    stats: dict | None = None,
) -> WorkspaceResponse:
    stats = stats or {}
    folder_activity = stats.get("folder_last_activity_at")
    file_activity = stats.get("file_last_activity_at")
    last_activity = max(
        (value for value in (workspace.created_at, folder_activity, file_activity) if value),
        default=None,
    )
    return WorkspaceResponse(
        id=str(workspace.id),
        name=workspace.name,
        type=workspace.type,
        owner_id=str(workspace.owner_id),
        owner_display_name=getattr(owner, "display_name", None) if owner else None,
        owner_email=getattr(owner, "email", None) if owner else None,
        created_at=workspace.created_at.isoformat(),
        is_deleted=workspace.is_deleted,
        folder_count=int(stats.get("folder_count") or 0),
        file_count=int(stats.get("file_count") or 0),
        storage_bytes=int(stats.get("storage_bytes") or 0),
        last_activity_at=last_activity.isoformat() if last_activity else None,
    )


async def _workspace_summary_context(db: AsyncSession, workspaces: list[Workspace]):
    if not workspaces:
        return {}, {}

    workspace_ids = [workspace.id for workspace in workspaces]
    owner_ids = {workspace.owner_id for workspace in workspaces}

    owner_result = await db.execute(select(User).where(User.id.in_(owner_ids)))
    owners_by_id = {owner.id: owner for owner in owner_result.scalars().all()}

    summaries = {
        workspace.id: {
            "folder_count": 0,
            "file_count": 0,
            "storage_bytes": 0,
            "folder_last_activity_at": None,
            "file_last_activity_at": None,
        }
        for workspace in workspaces
    }

    folder_result = await db.execute(
        select(
            Folder.workspace_id,
            func.count(Folder.id).label("folder_count"),
            func.max(Folder.updated_at).label("folder_last_activity_at"),
        )
        .where(
            and_(
                Folder.workspace_id.in_(workspace_ids),
                Folder.is_deleted == False,  # noqa: E712
            )
        )
        .group_by(Folder.workspace_id)
    )
    for workspace_id, folder_count, folder_last_activity_at in folder_result.all():
        summaries[workspace_id]["folder_count"] = folder_count
        summaries[workspace_id]["folder_last_activity_at"] = folder_last_activity_at

    file_result = await db.execute(
        select(
            Folder.workspace_id,
            func.count(FileRecord.id).label("file_count"),
            func.coalesce(func.sum(FileRecord.size_bytes), 0).label("storage_bytes"),
            func.max(FileRecord.updated_at).label("file_last_activity_at"),
        )
        .join(Folder, FileRecord.folder_id == Folder.id)
        .where(
            and_(
                Folder.workspace_id.in_(workspace_ids),
                Folder.is_deleted == False,  # noqa: E712
                FileRecord.is_deleted == False,  # noqa: E712
            )
        )
        .group_by(Folder.workspace_id)
    )
    for workspace_id, file_count, storage_bytes, file_last_activity_at in file_result.all():
        summaries[workspace_id]["file_count"] = file_count
        summaries[workspace_id]["storage_bytes"] = storage_bytes
        summaries[workspace_id]["file_last_activity_at"] = file_last_activity_at

    return owners_by_id, summaries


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
    return _workspace_response(workspace, owner=user)


@router.get("", response_model=list[WorkspaceResponse])
async def list_workspaces(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all workspaces the current user has access to (i.e., owns or is a member of)."""
    workspaces = await list_accessible_workspaces(db, user)
    if not workspaces:
        workspaces = [await ensure_default_workspace(db, user)]
    owners_by_id, summaries = await _workspace_summary_context(db, workspaces)
    return [
        _workspace_response(ws, owner=owners_by_id.get(ws.owner_id), stats=summaries.get(ws.id))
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
    owners_by_id, summaries = await _workspace_summary_context(db, [workspace])
    return _workspace_response(
        workspace,
        owner=owners_by_id.get(workspace.owner_id),
        stats=summaries.get(workspace.id),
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
    if workspace.owner_id != user.id and not await is_records_administrator(db, user):
        if not await can_access(db, user, "workspace", workspace_id, "viewer"):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only owner or admin can update workspace")
        await require_permission(db, user, "workspace", workspace_id, "manager")
    if data.name is not None:
        workspace.name = data.name
    await db.commit()
    await db.refresh(workspace)
    owners_by_id, summaries = await _workspace_summary_context(db, [workspace])
    return _workspace_response(
        workspace,
        owner=owners_by_id.get(workspace.owner_id),
        stats=summaries.get(workspace.id),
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
    if not await is_records_administrator(db, user):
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
