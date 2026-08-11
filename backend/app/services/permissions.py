"""Permission evaluation and access filtering."""

import uuid
from collections.abc import Iterable

from fastapi import HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models
from app.services import rbac


PERMISSION_RANK = {
    "viewer": 10,
    "commenter": 20,
    "downloader": 30,
    "contributor": 40,
    "editor": 50,
    "manager": 60,
    "owner": 70,
}

VALID_SUBJECT_TYPES = {"user", "group"}
VALID_RESOURCE_TYPES = {"workspace", "folder", "file"}
VALID_PERMISSION_LEVELS = set(PERMISSION_RANK)


def normalize_permission(level: str) -> str:
    normalized = level.lower().strip()
    if normalized not in PERMISSION_RANK:
        raise ValueError(f"Unknown permission level: {level}")
    return normalized


def has_permission(actual: str | None, required: str) -> bool:
    if actual is None:
        return False
    return PERMISSION_RANK.get(actual, 0) >= PERMISSION_RANK[required]


def highest_permission(levels: Iterable[str | None]) -> str | None:
    valid_levels = [level for level in levels if level in PERMISSION_RANK]
    if not valid_levels:
        return None
    return max(valid_levels, key=lambda level: PERMISSION_RANK[level])


async def has_unrestricted_resource_access(db: AsyncSession, user) -> bool:
    """Resource access is always derived from ownership, membership, or a grant.

    Technical administration is deliberately not a data-plane bypass.
    """

    return False


async def _get_workspace(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    include_deleted: bool = False,
):
    query = select(models.Workspace).where(models.Workspace.id == workspace_id)
    if not include_deleted:
        query = query.where(models.Workspace.is_deleted == False)  # noqa: E712
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def _get_folder(
    db: AsyncSession,
    folder_id: uuid.UUID,
    include_deleted: bool = False,
):
    query = select(models.Folder).where(models.Folder.id == folder_id)
    if not include_deleted:
        query = query.where(models.Folder.is_deleted == False)  # noqa: E712
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def _get_file(
    db: AsyncSession,
    file_id: uuid.UUID,
    include_deleted: bool = False,
):
    query = select(models.FileRecord).where(models.FileRecord.id == file_id)
    if not include_deleted:
        query = query.where(models.FileRecord.is_deleted == False)  # noqa: E712
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def _user_group_ids(db: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    result = await db.execute(
        select(models.GroupMember.group_id).where(models.GroupMember.user_id == user_id)
    )
    return list(result.scalars().all())


async def _workspace_member_levels(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    group_ids: list[uuid.UUID],
) -> list[str]:
    subject_filters = [models.WorkspaceMember.user_id == user_id]
    if group_ids:
        subject_filters.append(models.WorkspaceMember.group_id.in_(group_ids))

    result = await db.execute(
        select(models.WorkspaceMember.permission_level).where(
            and_(
                models.WorkspaceMember.workspace_id == workspace_id,
                or_(*subject_filters),
            )
        )
    )
    return [normalize_permission(level) for level in result.scalars().all()]


async def _explicit_grant_levels(
    db: AsyncSession,
    resource_type: str,
    resource_id: uuid.UUID,
    user_id: uuid.UUID,
    group_ids: list[uuid.UUID],
) -> list[str]:
    subject_filters = [
        and_(
            models.ResourcePermission.subject_type == "user",
            models.ResourcePermission.subject_id == user_id,
        )
    ]
    if group_ids:
        subject_filters.append(
            and_(
                models.ResourcePermission.subject_type == "group",
                models.ResourcePermission.subject_id.in_(group_ids),
            )
        )

    result = await db.execute(
        select(models.ResourcePermission.permission_level).where(
            and_(
                models.ResourcePermission.resource_type == resource_type,
                models.ResourcePermission.resource_id == resource_id,
                or_(*subject_filters),
            )
        )
    )
    return [normalize_permission(level) for level in result.scalars().all()]


async def _folder_ancestor_ids(db: AsyncSession, folder_id: uuid.UUID) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    current_id: uuid.UUID | None = folder_id
    seen: set[uuid.UUID] = set()

    while current_id and current_id not in seen:
        seen.add(current_id)
        folder = await _get_folder(db, current_id, include_deleted=True)
        if not folder:
            break
        ids.append(folder.id)
        current_id = folder.parent_id

    return ids


async def get_effective_permission(
    db: AsyncSession,
    user,
    resource_type: str,
    resource_id: uuid.UUID,
    include_deleted: bool = False,
) -> str | None:
    """Return the strongest permission the user has on a resource."""
    if resource_type not in VALID_RESOURCE_TYPES:
        raise ValueError(f"Unknown resource type: {resource_type}")

    if await has_unrestricted_resource_access(db, user):
        if await resource_exists(db, resource_type, resource_id, include_deleted=include_deleted):
            return "owner"
        return None

    group_ids = await _user_group_ids(db, user.id)
    levels: list[str | None] = []

    if resource_type == "workspace":
        workspace = await _get_workspace(db, resource_id, include_deleted=include_deleted)
        if not workspace:
            return None
        if workspace.owner_id == user.id:
            levels.append("owner")
        levels.extend(await _workspace_member_levels(db, workspace.id, user.id, group_ids))
        levels.extend(await _explicit_grant_levels(db, "workspace", workspace.id, user.id, group_ids))
        return highest_permission(levels)

    if resource_type == "folder":
        folder = await _get_folder(db, resource_id, include_deleted=include_deleted)
        if not folder:
            return None
        if folder.created_by_id == user.id:
            levels.append("owner")
        levels.append(
            await get_effective_permission(
                db,
                user,
                "workspace",
                folder.workspace_id,
                include_deleted=include_deleted,
            )
        )
        for ancestor_id in await _folder_ancestor_ids(db, folder.id):
            levels.extend(await _explicit_grant_levels(db, "folder", ancestor_id, user.id, group_ids))
        return highest_permission(levels)

    file_record = await _get_file(db, resource_id, include_deleted=include_deleted)
    if not file_record:
        return None
    if file_record.uploaded_by == user.id:
        levels.append("owner")
    levels.extend(await _explicit_grant_levels(db, "file", file_record.id, user.id, group_ids))
    folder = await _get_folder(db, file_record.folder_id, include_deleted=True)
    if folder:
        levels.append(
            await get_effective_permission(
                db,
                user,
                "folder",
                folder.id,
                include_deleted=include_deleted,
            )
        )
    return highest_permission(levels)


async def resource_exists(
    db: AsyncSession,
    resource_type: str,
    resource_id: uuid.UUID,
    include_deleted: bool = False,
) -> bool:
    if resource_type == "workspace":
        return await _get_workspace(db, resource_id, include_deleted=include_deleted) is not None
    if resource_type == "folder":
        return await _get_folder(db, resource_id, include_deleted=include_deleted) is not None
    if resource_type == "file":
        return await _get_file(db, resource_id, include_deleted=include_deleted) is not None
    return False


async def require_permission(
    db: AsyncSession,
    user,
    resource_type: str,
    resource_id: uuid.UUID,
    required_level: str,
    include_deleted: bool = False,
):
    required_level = normalize_permission(required_level)
    effective_level = await get_effective_permission(
        db,
        user,
        resource_type,
        resource_id,
        include_deleted=include_deleted,
    )
    if effective_level is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{resource_type.title()} not found")
    if not has_permission(effective_level, required_level):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
    return effective_level


async def can_access(
    db: AsyncSession,
    user,
    resource_type: str,
    resource_id: uuid.UUID,
    required_level: str = "viewer",
    include_deleted: bool = False,
) -> bool:
    effective_level = await get_effective_permission(
        db,
        user,
        resource_type,
        resource_id,
        include_deleted=include_deleted,
    )
    return has_permission(effective_level, normalize_permission(required_level))


async def list_accessible_workspaces(db: AsyncSession, user) -> list:
    result = await db.execute(
        select(models.Workspace).where(models.Workspace.is_deleted == False)  # noqa: E712
    )
    workspaces = result.scalars().all()
    return [
        workspace
        for workspace in workspaces
        if await can_perform_action(db, user, "workspace", workspace.id, "discover")
    ]


async def filter_accessible_files(
    db: AsyncSession,
    user,
    files: Iterable,
    required_level: str = "viewer",
    include_deleted: bool = False,
) -> list:
    required_level = normalize_permission(required_level)
    return [
        file_record
        for file_record in files
        if (
            await can_perform_action(
                db,
                user,
                "file",
                file_record.id,
                "view",
                include_deleted=include_deleted,
            )
            if required_level == "viewer"
            else await can_access(
                db,
                user,
                "file",
                file_record.id,
                required_level=required_level,
                include_deleted=include_deleted,
            )
        )
    ]


# The document policy keeps automatic role/station scope separate from this
# module's ordinary ownership, membership, group, and explicit-grant levels.
from app.services.document_access import (  # noqa: E402
    AccessDecision,
    AutomaticScope,
    DocumentAction,
    automatic_scope,
    can_perform_action,
    require_action,
)
