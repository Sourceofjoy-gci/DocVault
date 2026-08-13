"""Folder API endpoints."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, field_validator
from sqlalchemy import select, and_, or_, false, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, get_current_active_user
import app.models as models
from app.models import User, Workspace, Folder, FileRecord
from app.services.permissions import can_perform_action, require_action, require_permission

try:
    from app.tasks.audit import log_audit
    _audit_available = True
    import app.tasks.audit as audit_module
    # Force eager mode so celery doesn't try to connect to a broker during tests
    audit_module.log_audit.delay = lambda *a, **k: None
except ImportError:
    _audit_available = False

router = APIRouter(prefix="/folders", tags=["folders"])


class CreateFolder(BaseModel):
    name: str
    workspace_id: uuid.UUID
    parent_id: uuid.UUID | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Folder name cannot be empty")
        if "/" in v or "\\" in v:
            raise ValueError("Folder name cannot contain '/' or '\\\\'")
        return v.strip()


class UpdateFolder(BaseModel):
    name: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if v is None:
            return v
        if not v.strip():
            raise ValueError("Folder name cannot be empty")
        if "/" in v or "\\" in v:
            raise ValueError("Folder name cannot contain '/' or '\\\\'")
        return v.strip()


class MoveFolder(BaseModel):
    new_parent_id: uuid.UUID | None


class TransferOwnership(BaseModel):
    new_owner_id: uuid.UUID


class EnsureFolderPath(BaseModel):
    workspace_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    path: list[str]

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("Path must contain at least one folder name")
        cleaned = []
        for segment in value:
            name = segment.strip()
            if not name:
                raise ValueError("Folder path cannot contain empty segments")
            if "/" in name or "\\" in name:
                raise ValueError("Folder path segments cannot contain '/' or '\\\\'")
            cleaned.append(name)
        return cleaned


class FolderResponse(BaseModel):
    id: str
    name: str
    parent_id: str | None
    workspace_id: str
    created_by_id: str
    created_at: str
    updated_at: str
    is_deleted: bool
    deleted_at: str | None

    model_config = {"from_attributes": True}


class BreadcrumbItem(BaseModel):
    id: str
    name: str


class ContentsResponse(BaseModel):
    items: list
    total: int
    skip: int
    limit: int


class EnsureFolderPathResponse(BaseModel):
    folder: FolderResponse
    path: list[FolderResponse]


class TreeNode(BaseModel):
    id: str
    name: str
    children: list["TreeNode"] = []

    model_config = {"from_attributes": True}


def folder_to_item(folder: Folder) -> dict:
    return {
        "type": "folder",
        "id": str(folder.id),
        "name": folder.name,
        "parent_id": str(folder.parent_id) if folder.parent_id else None,
        "workspace_id": str(folder.workspace_id),
        "created_by_id": str(folder.created_by_id),
        "created_at": folder.created_at.isoformat(),
        "updated_at": folder.updated_at.isoformat(),
        "is_deleted": folder.is_deleted,
    }


def folder_to_response(folder: Folder) -> FolderResponse:
    return FolderResponse(
        id=str(folder.id),
        name=folder.name,
        parent_id=str(folder.parent_id) if folder.parent_id else None,
        workspace_id=str(folder.workspace_id),
        created_by_id=str(folder.created_by_id),
        created_at=folder.created_at.isoformat(),
        updated_at=folder.updated_at.isoformat(),
        is_deleted=folder.is_deleted,
        deleted_at=folder.deleted_at.isoformat() if folder.deleted_at else None,
    )


async def get_folder_or_404(db: AsyncSession, folder_id: uuid.UUID, include_deleted: bool = False) -> Folder:
    """Helper to get a folder by ID or raise 404."""
    query = select(Folder).where(Folder.id == folder_id)
    if not include_deleted:
        query = query.where(Folder.is_deleted == False)  # noqa: E712
    result = await db.execute(query)
    folder = result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")
    return folder


async def can_navigate_folder(db: AsyncSession, user: User, folder_id: uuid.UUID) -> bool:
    return await can_perform_action(db, user, "folder", folder_id, "view") or await can_perform_action(
        db, user, "folder", folder_id, "traverse"
    )


async def check_circular_reference(db: AsyncSession, folder_id: uuid.UUID, new_parent_id: uuid.UUID) -> bool:
    """Check if new_parent_id is a descendant of folder_id (would create cycle)."""
    # BFS: walk down from folder_id and see if we reach new_parent_id
    to_visit = [folder_id]
    visited: set[uuid.UUID] = set()
    while to_visit:
        current = to_visit.pop()
        if current in visited:
            continue
        visited.add(current)
        result = await db.execute(
            select(Folder).where(
                and_(
                    Folder.parent_id == current,
                    Folder.is_deleted == False,  # noqa: E712
                )
            )
        )
        children = result.scalars().all()
        for child in children:
            if child.id == new_parent_id:
                return True  # Circular!
            to_visit.append(child.id)
    return False


async def permanently_delete_folder_tree(db: AsyncSession, folder_id: uuid.UUID) -> None:
    """Delete a folder, its descendants, and contained file records."""
    from app.models import FileRecord, FileVersion, FileStar

    child_result = await db.execute(select(Folder).where(Folder.parent_id == folder_id))
    for child in child_result.scalars().all():
        await permanently_delete_folder_tree(db, child.id)

    file_result = await db.execute(select(FileRecord).where(FileRecord.folder_id == folder_id))
    files = file_result.scalars().all()
    for file_record in files:
        file_record.current_version_id = None
    await db.flush()
    for file_record in files:
        await db.execute(delete(FileStar).where(FileStar.file_id == file_record.id))
        await db.execute(delete(FileVersion).where(FileVersion.file_id == file_record.id))
        await db.delete(file_record)

    folder_result = await db.execute(select(Folder).where(Folder.id == folder_id))
    folder = folder_result.scalar_one_or_none()
    if folder:
        await db.delete(folder)


async def collect_folder_tree_resources(
    db: AsyncSession, folder_id: uuid.UUID
) -> tuple[list[Folder], list[FileRecord]]:
    """Snapshot every folder and file removed by a recursive permanent delete."""
    folders: list[Folder] = []
    files: list[FileRecord] = []
    pending = [folder_id]
    seen: set[uuid.UUID] = set()
    while pending:
        current_id = pending.pop()
        if current_id in seen:
            continue
        seen.add(current_id)
        folder = (
            await db.execute(select(Folder).where(Folder.id == current_id))
        ).scalar_one_or_none()
        if folder is None:
            continue
        folders.append(folder)
        files.extend(
            (
                await db.execute(
                    select(FileRecord).where(FileRecord.folder_id == current_id)
                )
            )
            .scalars()
            .all()
        )
        child_ids = (
            await db.execute(select(Folder.id).where(Folder.parent_id == current_id))
        ).scalars().all()
        pending.extend(child_ids)
    return folders, files


@router.get("", response_model=ContentsResponse)
async def get_workspace_root_contents(
    workspace_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List root-level folders in a workspace."""
    ws_result = await db.execute(
        select(Workspace).where(
            and_(
                Workspace.id == workspace_id,
                Workspace.is_deleted == False,  # noqa: E712
            )
        )
    )
    if not ws_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")

    await require_action(db, user, "workspace", workspace_id, "traverse")
    folders_result = await db.execute(
        select(Folder)
        .where(
            and_(
                Folder.workspace_id == workspace_id,
                Folder.parent_id.is_(None),
                Folder.is_deleted == False,  # noqa: E712
            )
        )
        .order_by(Folder.name)
    )
    folders = [
        folder
        for folder in folders_result.scalars().all()
        if await can_navigate_folder(db, user, folder.id)
    ]
    total = len(folders)
    items = [folder_to_item(folder) for folder in folders[skip : skip + limit]]
    return ContentsResponse(items=items, total=total, skip=skip, limit=limit)


@router.post("", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
async def create_folder(
    data: CreateFolder,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create a new folder in a workspace."""
    # Verify workspace exists
    ws_result = await db.execute(
        select(Workspace).where(
            and_(
                Workspace.id == data.workspace_id,
                Workspace.is_deleted == False,  # noqa: E712
            )
        )
    )
    if not ws_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    await require_permission(db, user, "workspace", data.workspace_id, "contributor")
    # If parent_id provided, verify it exists and belongs to same workspace
    if data.parent_id:
        parent = await get_folder_or_404(db, data.parent_id)
        await require_permission(db, user, "folder", parent.id, "contributor")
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
    if _audit_available and log_audit:
        try:
            log_audit.delay(str(user.id), "create", "folder", str(folder.id))
        except Exception:
            pass
    return FolderResponse(
        id=str(folder.id),
        name=folder.name,
        parent_id=str(folder.parent_id) if folder.parent_id else None,
        workspace_id=str(folder.workspace_id),
        created_by_id=str(folder.created_by_id),
        created_at=folder.created_at.isoformat(),
        updated_at=folder.updated_at.isoformat(),
        is_deleted=folder.is_deleted,
        deleted_at=folder.deleted_at.isoformat() if folder.deleted_at else None,
    )


@router.post("/ensure-path", response_model=EnsureFolderPathResponse)
async def ensure_folder_path(
    data: EnsureFolderPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create or reuse a nested folder path for folder uploads."""
    ws_result = await db.execute(
        select(Workspace).where(
            and_(
                Workspace.id == data.workspace_id,
                Workspace.is_deleted == False,  # noqa: E712
            )
        )
    )
    if not ws_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")

    await require_permission(db, user, "workspace", data.workspace_id, "contributor")

    current_parent_id = data.parent_id
    if current_parent_id:
        parent = await get_folder_or_404(db, current_parent_id)
        await require_permission(db, user, "folder", parent.id, "contributor")
        if parent.workspace_id != data.workspace_id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Parent folder must be in the same workspace",
            )

    path_folders: list[Folder] = []
    for segment in data.path:
        parent_filter = Folder.parent_id.is_(None) if current_parent_id is None else Folder.parent_id == current_parent_id
        result = await db.execute(
            select(Folder)
            .where(
                and_(
                    Folder.workspace_id == data.workspace_id,
                    parent_filter,
                    Folder.name == segment,
                    Folder.is_deleted == False,  # noqa: E712
                )
            )
            .order_by(Folder.created_at.asc())
            .limit(1)
        )
        folder = result.scalar_one_or_none()
        if folder:
            await require_permission(db, user, "folder", folder.id, "contributor")
        else:
            if current_parent_id:
                await require_permission(db, user, "folder", current_parent_id, "contributor")
            folder = Folder(
                name=segment,
                workspace_id=data.workspace_id,
                parent_id=current_parent_id,
                created_by_id=user.id,
            )
            db.add(folder)
            await db.flush()
        path_folders.append(folder)
        current_parent_id = folder.id

    await db.commit()
    return EnsureFolderPathResponse(
        folder=folder_to_response(path_folders[-1]),
        path=[folder_to_response(folder) for folder in path_folders],
    )


@router.get("/trash", response_model=list[FolderResponse])
async def list_trashed_folders(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all trashed folders the current user can access."""
    result = await db.execute(
        select(Folder)
        .where(Folder.is_deleted == True)  # noqa: E712
        .order_by(Folder.deleted_at.desc())
    )
    folders = []
    for folder in result.scalars().all():
        if await can_perform_action(
            db,
            user,
            "folder",
            folder.id,
            "restore",
            include_deleted=True,
        ):
            folders.append(folder)
    return [
        FolderResponse(
            id=str(f.id),
            name=f.name,
            parent_id=str(f.parent_id) if f.parent_id else None,
            workspace_id=str(f.workspace_id),
            created_by_id=str(f.created_by_id),
            created_at=f.created_at.isoformat(),
            updated_at=f.updated_at.isoformat(),
            is_deleted=f.is_deleted,
            deleted_at=f.deleted_at.isoformat() if f.deleted_at else None,
        )
        for f in folders
    ]


@router.get("/{folder_id}", response_model=FolderResponse)
async def get_folder(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Get folder details with children and files."""
    folder = await get_folder_or_404(db, folder_id)
    await require_action(db, user, "folder", folder.id, "traverse")
    return FolderResponse(
        id=str(folder.id),
        name=folder.name,
        parent_id=str(folder.parent_id) if folder.parent_id else None,
        workspace_id=str(folder.workspace_id),
        created_by_id=str(folder.created_by_id),
        created_at=folder.created_at.isoformat(),
        updated_at=folder.updated_at.isoformat(),
        is_deleted=folder.is_deleted,
        deleted_at=folder.deleted_at.isoformat() if folder.deleted_at else None,
    )


@router.get("/{folder_id}/contents", response_model=ContentsResponse)
async def get_folder_contents(
    folder_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List immediate children (folders + files) in a folder with pagination."""
    await get_folder_or_404(db, folder_id)
    await require_action(db, user, "folder", folder_id, "traverse")
    # Count total children
    from app.models import FileRecord, FileStar
    folders_result = await db.execute(
        select(Folder).where(
            and_(
                Folder.parent_id == folder_id,
                Folder.is_deleted == False,  # noqa: E712
            )
        )
    )
    files_result = await db.execute(
        select(FileRecord).where(
            and_(
                FileRecord.folder_id == folder_id,
                FileRecord.is_deleted == False,  # noqa: E712
            )
        )
    )
    all_items = []
    for f in folders_result.scalars().all():
        if not await can_navigate_folder(db, user, f.id):
            continue
        all_items.append(folder_to_item(f))
    file_records = files_result.scalars().all()
    file_ids = [fr.id for fr in file_records]
    starred_ids: set[uuid.UUID] = set()
    if file_ids:
        starred_result = await db.execute(
            select(FileStar.file_id).where(
                and_(
                    FileStar.user_id == user.id,
                    FileStar.file_id.in_(file_ids),
                )
            )
        )
        starred_ids = set(starred_result.scalars().all())
    for fr in file_records:
        if not await can_perform_action(db, user, "file", fr.id, "view"):
            continue
        all_items.append({
            "type": "file",
            "id": str(fr.id),
            "name": fr.name,
            "size_bytes": fr.size_bytes,
            "mime_type": fr.mime_type,
            "hash_sha256": fr.hash_sha256,
            "folder_id": str(fr.folder_id),
            "uploaded_by": str(fr.uploaded_by),
            "current_version_id": str(fr.current_version_id) if fr.current_version_id else None,
            "created_at": fr.created_at.isoformat(),
            "updated_at": fr.updated_at.isoformat(),
            "is_deleted": fr.is_deleted,
            "deleted_at": fr.deleted_at.isoformat() if fr.deleted_at else None,
            "is_starred": fr.id in starred_ids,
        })
    total = len(all_items)
    paginated = all_items[skip : skip + limit]
    return ContentsResponse(items=paginated, total=total, skip=skip, limit=limit)


@router.get("/{folder_id}/tree", response_model=TreeNode)
async def get_folder_tree(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Get full recursive tree below this folder."""
    folder = await get_folder_or_404(db, folder_id)
    await require_action(db, user, "folder", folder.id, "traverse")

    async def build_tree(parent_id: uuid.UUID) -> list[TreeNode]:
        result = await db.execute(
            select(Folder).where(
                and_(
                    Folder.parent_id == parent_id,
                    Folder.is_deleted == False,  # noqa: E712
                )
            )
        )
        children = result.scalars().all()
        nodes = []
        for child in children:
            if not await can_navigate_folder(db, user, child.id):
                continue
            child_nodes = await build_tree(child.id)
            nodes.append(TreeNode(
                id=str(child.id),
                name=child.name,
                children=child_nodes,
            ))
        return nodes

    children = await build_tree(folder_id)
    return TreeNode(
        id=str(folder.id),
        name=folder.name,
        children=children,
    )


@router.get("/{folder_id}/breadcrumb", response_model=list[BreadcrumbItem])
async def get_folder_breadcrumb(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Resolve full path from root to this folder."""
    await get_folder_or_404(db, folder_id)
    await require_action(db, user, "folder", folder_id, "traverse")
    path: list[BreadcrumbItem] = []
    current_id: uuid.UUID | None = folder_id
    while current_id:
        result = await db.execute(
            select(Folder).where(Folder.id == current_id)
        )
        folder = result.scalar_one_or_none()
        if not folder:
            break
        if await can_navigate_folder(db, user, folder.id):
            path.append(BreadcrumbItem(id=str(folder.id), name=folder.name))
        current_id = folder.parent_id
    path.reverse()
    return path


@router.patch("/{folder_id}", response_model=FolderResponse)
async def rename_folder(
    folder_id: uuid.UUID,
    data: UpdateFolder,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Rename a folder (move is separate endpoint)."""
    folder = await get_folder_or_404(db, folder_id)
    await require_action(db, user, "folder", folder.id, "rename")
    if data.name is not None:
        folder.name = data.name
    await db.commit()
    await db.refresh(folder)
    return FolderResponse(
        id=str(folder.id),
        name=folder.name,
        parent_id=str(folder.parent_id) if folder.parent_id else None,
        workspace_id=str(folder.workspace_id),
        created_by_id=str(folder.created_by_id),
        created_at=folder.created_at.isoformat(),
        updated_at=folder.updated_at.isoformat(),
        is_deleted=folder.is_deleted,
        deleted_at=folder.deleted_at.isoformat() if folder.deleted_at else None,
    )


@router.post("/{folder_id}/move", response_model=FolderResponse)
async def move_folder(
    folder_id: uuid.UUID,
    data: MoveFolder,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Move folder to new parent. Validates no circular reference."""
    folder = await get_folder_or_404(db, folder_id)
    await require_action(db, user, "folder", folder.id, "move")
    new_parent_id = data.new_parent_id
    # Cannot move to itself
    if new_parent_id == folder_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot move folder to itself")
    # If moving to root (new_parent_id=None), just clear parent
    if new_parent_id is None:
        await require_action(db, user, "workspace", folder.workspace_id, "move_into")
        folder.parent_id = None
        await db.commit()
        await db.refresh(folder)
        return FolderResponse(
            id=str(folder.id),
            name=folder.name,
            parent_id=None,
            workspace_id=str(folder.workspace_id),
            created_by_id=str(folder.created_by_id),
            created_at=folder.created_at.isoformat(),
            updated_at=folder.updated_at.isoformat(),
            is_deleted=folder.is_deleted,
            deleted_at=folder.deleted_at.isoformat() if folder.deleted_at else None,
        )
    # Verify new parent exists
    new_parent = await get_folder_or_404(db, new_parent_id)
    await require_action(db, user, "folder", new_parent.id, "move_into")
    # Must be same workspace
    if new_parent.workspace_id != folder.workspace_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot move folder to different workspace")
    # Check for circular reference - new parent must not be a descendant of folder
    is_circular = await check_circular_reference(db, folder_id, new_parent_id)
    if is_circular:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot move folder to its own descendant (circular reference)")
    folder.parent_id = new_parent_id
    await db.commit()
    await db.refresh(folder)
    return FolderResponse(
        id=str(folder.id),
        name=folder.name,
        parent_id=str(folder.parent_id) if folder.parent_id else None,
        workspace_id=str(folder.workspace_id),
        created_by_id=str(folder.created_by_id),
        created_at=folder.created_at.isoformat(),
        updated_at=folder.updated_at.isoformat(),
        is_deleted=folder.is_deleted,
        deleted_at=folder.deleted_at.isoformat() if folder.deleted_at else None,
    )


@router.post("/{folder_id}/transfer-ownership", response_model=FolderResponse)
async def transfer_folder_ownership(
    folder_id: uuid.UUID,
    data: TransferOwnership,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Transfer folder ownership to another active user."""
    folder = await get_folder_or_404(db, folder_id, include_deleted=True)
    await require_permission(db, user, "folder", folder.id, "manager", include_deleted=True)
    target_result = await db.execute(
        select(User).where(and_(User.id == data.new_owner_id, User.is_active == True))  # noqa: E712
    )
    target = target_result.scalar_one_or_none()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "New owner not found")
    old_owner_id = folder.created_by_id
    folder.created_by_id = target.id
    if _audit_available:
        log_audit.delay(
            str(user.id),
            "ownership.transfer",
            "folder",
            str(folder.id),
            metadata={"from_user_id": str(old_owner_id), "to_user_id": str(target.id)},
        )
    await db.commit()
    await db.refresh(folder)
    return folder_to_response(folder)


@router.delete("/{folder_id}")
async def delete_folder(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Soft-delete a folder (move to trash)."""
    folder = await get_folder_or_404(db, folder_id)
    await require_action(db, user, "folder", folder.id, "trash")
    folder.is_deleted = True
    folder.deleted_at = datetime.utcnow()
    await db.commit()
    if _audit_available and log_audit:
        try:
            log_audit.delay(str(user.id), "delete", "folder", str(folder_id))
        except Exception:
            pass
    return {"message": "Folder moved to trash"}


@router.post("/{folder_id}/restore")
async def restore_folder(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Restore folder from trash. Restores parent chain if parents were also trashed."""
    # First check if folder exists (may be deleted)
    result = await db.execute(
        select(Folder).where(Folder.id == folder_id).with_for_update()
    )
    folder = result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")
    await require_action(db, user, "folder", folder.id, "restore", include_deleted=True)
    deleted_parents: list[Folder] = []
    current_parent_id = folder.parent_id
    seen: set[uuid.UUID] = set()
    while current_parent_id and current_parent_id not in seen:
        seen.add(current_parent_id)
        parent_result = await db.execute(
            select(Folder).where(Folder.id == current_parent_id).with_for_update()
        )
        parent = parent_result.scalar_one_or_none()
        if not parent:
            break
        if parent.is_deleted:
            await require_action(
                db,
                user,
                "folder",
                parent.id,
                "restore",
                include_deleted=True,
            )
            deleted_parents.append(parent)
        current_parent_id = parent.parent_id
    # Mutate only after the complete parent chain has been authorized.
    folder.is_deleted = False
    folder.deleted_at = None
    for parent in deleted_parents:
        parent.is_deleted = False
        parent.deleted_at = None
    await db.commit()
    return {"message": "Folder restored successfully"}


@router.delete("/{folder_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
async def permanently_delete_folder(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Permanently delete a trashed folder and its contents."""
    result = await db.execute(select(Folder).where(Folder.id == folder_id))
    folder = result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")

    decision = await require_action(
        db, user, "folder", folder.id, "permanent_delete", include_deleted=True
    )
    if not folder.is_deleted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Move folder to trash before permanent deletion")

    tree_folders, tree_files = await collect_folder_tree_resources(db, folder.id)
    file_ids = [file_record.id for file_record in tree_files]
    if file_ids:
        from app.models import LegalHold

        # Coordinate with legal-hold placement by locking every contained file
        # in stable order before evaluating the hold invariant.
        await db.execute(
            select(FileRecord.id)
            .where(FileRecord.id.in_(sorted(file_ids, key=str)))
            .order_by(FileRecord.id)
            .with_for_update()
        )

        hold_result = await db.execute(
            select(LegalHold).where(
                and_(
                    LegalHold.file_id.in_(file_ids),
                    LegalHold.released_at.is_(None),
                )
            ).limit(1)
        )
        if hold_result.scalar_one_or_none():
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Folder contains a file under legal hold and cannot be permanently deleted",
            )

    for file_record in tree_files:
        db.add(
            models.AuditEntry(
                user_id=user.id,
                action="file.permanently_deleted",
                resource_type="file",
                resource_id=file_record.id,
                metadata_={
                    "name": file_record.name,
                    "owner_id": str(file_record.uploaded_by),
                    "authorization_source": decision.source,
                },
            )
        )
    for tree_folder in tree_folders:
        db.add(
            models.AuditEntry(
                user_id=user.id,
                action="folder.permanently_deleted",
                resource_type="folder",
                resource_id=tree_folder.id,
                metadata_={
                    "name": tree_folder.name,
                    "creator_id": str(tree_folder.created_by_id),
                    "authorization_source": decision.source,
                },
            )
        )
    await db.flush()
    await permanently_delete_folder_tree(db, folder.id)
    await db.commit()
    return None


@router.get("/{folder_id}/trash", response_model=list[FolderResponse])
async def get_folder_trash(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all trashed items within this folder."""
    await get_folder_or_404(db, folder_id, include_deleted=True)
    await require_action(db, user, "folder", folder_id, "view", include_deleted=True)
    result = await db.execute(
        select(Folder).where(
            and_(
                Folder.parent_id == folder_id,
                Folder.is_deleted == True,  # noqa: E712
            )
        )
    )
    folders = result.scalars().all()
    return [
        FolderResponse(
            id=str(f.id),
            name=f.name,
            parent_id=str(f.parent_id) if f.parent_id else None,
            workspace_id=str(f.workspace_id),
            created_by_id=str(f.created_by_id),
            created_at=f.created_at.isoformat(),
            updated_at=f.updated_at.isoformat(),
            is_deleted=f.is_deleted,
            deleted_at=f.deleted_at.isoformat() if f.deleted_at else None,
        )
        for f in folders
    ]
