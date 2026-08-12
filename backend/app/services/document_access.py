"""Action-aware role and station document policy."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models
from app.services import rbac, stations


DocumentAction = Literal[
    "discover",
    "traverse",
    "view",
    "preview",
    "download",
    "upload_version",
    "rename",
    "move",
    "move_into",
    "share",
    "trash",
    "restore",
    "permanent_delete",
    "transfer_ownership",
    "upload_new",
]
AutomaticScope = Literal["global", "station", "traversal"]

GLOBAL_DOCUMENT_ROLES = {"system_administrator", "master", "deputy_master"}
AUTOMATIC_MANAGEMENT_ACTIONS = {
    "discover",
    "traverse",
    "view",
    "preview",
    "download",
    "upload_version",
    "rename",
    "move",
    "move_into",
    "share",
    "trash",
    "restore",
}
EXPLICIT_ONLY_ACTIONS = {"transfer_ownership", "upload_new"}
BASE_LEVEL_FOR_ACTION = {
    "discover": "viewer",
    "traverse": "viewer",
    "view": "viewer",
    "preview": "viewer",
    "download": "downloader",
    "upload_version": "editor",
    "rename": "editor",
    "move": "editor",
    "move_into": "contributor",
    "share": "manager",
    "trash": "editor",
    "restore": "editor",
    "transfer_ownership": "manager",
    "upload_new": "contributor",
}


@dataclass(frozen=True)
class AccessDecision:
    allowed: bool
    source: str | None
    automatic_scope: AutomaticScope | None


def _validate_action(action: str) -> None:
    if action != "permanent_delete" and action not in BASE_LEVEL_FOR_ACTION:
        raise ValueError(f"Unknown document action: {action}")


async def _resource(db: AsyncSession, resource_type: str, resource_id: uuid.UUID, include_deleted: bool):
    if resource_type == "workspace":
        resource_model = models.Workspace
    elif resource_type == "folder":
        resource_model = models.Folder
    elif resource_type == "file":
        resource_model = models.FileRecord
    else:
        raise ValueError(f"Unknown resource type: {resource_type}")
    query = select(resource_model).where(resource_model.id == resource_id)
    if not include_deleted:
        query = query.where(resource_model.is_deleted == False)  # noqa: E712
    return (await db.execute(query)).scalar_one_or_none()


async def _folder_ancestry(db: AsyncSession, folder_id: uuid.UUID) -> list:
    """Return a folder and its ancestors, stopping safely at cycles."""
    folders: list = []
    seen: set[uuid.UUID] = set()
    current_id: uuid.UUID | None = folder_id
    while current_id is not None and current_id not in seen:
        seen.add(current_id)
        folder = await _resource(db, "folder", current_id, include_deleted=True)
        if folder is None:
            break
        folders.append(folder)
        current_id = folder.parent_id
    return folders


async def _station_scope_for_folder(
    db: AsyncSession,
    folder,
    assigned_stations: set[str],
    *,
    allow_traversal: bool = True,
) -> AutomaticScope | None:
    """Resolve station access only from estate roots in the folder's ancestry."""
    for ancestor in await _folder_ancestry(db, folder.id):
        estate_file = (
            await db.execute(select(models.EstateFile).where(models.EstateFile.folder_id == ancestor.id))
        ).scalar_one_or_none()
        if estate_file is not None:
            return (
                "station"
                if stations.estate_station_id(estate_file) in assigned_stations
                else None
            )

    if not allow_traversal:
        return None

    estates = (
        await db.execute(
            select(models.EstateFile).where(models.EstateFile.workspace_id == folder.workspace_id)
        )
    ).scalars().all()
    for estate_file in estates:
        if stations.estate_station_id(estate_file) not in assigned_stations:
            continue
        root = await _resource(db, "folder", estate_file.folder_id, include_deleted=True)
        if root is None:
            continue
        strict_ancestors = (await _folder_ancestry(db, root.id))[1:]
        if any(ancestor.id == folder.id for ancestor in strict_ancestors):
            return "traversal"
    return None


async def automatic_scope(
    db: AsyncSession,
    user,
    resource_type: str,
    resource_id: uuid.UUID,
    include_deleted: bool = False,
) -> AutomaticScope | None:
    """Return automatic role/station scope for an existing resource."""
    resource = await _resource(db, resource_type, resource_id, include_deleted)
    if resource is None:
        return None

    role_slugs = await rbac.effective_role_slugs(db, user)
    if role_slugs & GLOBAL_DOCUMENT_ROLES:
        return "global"
    if "assistant_master" not in role_slugs:
        return None

    assigned_stations = await stations.assigned_station_ids(db, user.id)
    if not assigned_stations:
        return None
    if resource_type == "workspace":
        estates = (
            await db.execute(select(models.EstateFile).where(models.EstateFile.workspace_id == resource.id))
        ).scalars().all()
        return "traversal" if any(
            stations.estate_station_id(estate_file) in assigned_stations for estate_file in estates
        ) else None
    if resource_type == "file":
        folder = await _resource(db, "folder", resource.folder_id, include_deleted=True)
        if folder is None:
            return None
        return await _station_scope_for_folder(
            db, folder, assigned_stations, allow_traversal=False
        )
    return await _station_scope_for_folder(db, resource, assigned_stations)


async def _decision(
    db: AsyncSession,
    user,
    resource_type: str,
    resource_id: uuid.UUID,
    action: str,
    include_deleted: bool,
) -> AccessDecision:
    from app.services import permissions

    _validate_action(action)
    if not await permissions.resource_exists(db, resource_type, resource_id, include_deleted):
        return AccessDecision(False, None, None)

    role_slugs = await rbac.effective_role_slugs(db, user)
    scope = await automatic_scope(db, user, resource_type, resource_id, include_deleted)
    if action == "permanent_delete":
        return AccessDecision(
            "system_administrator" in role_slugs,
            "global_role" if "system_administrator" in role_slugs else None,
            "global" if "system_administrator" in role_slugs else None,
        )

    ordinary_level = await permissions.get_effective_permission(
        db, user, resource_type, resource_id, include_deleted
    )
    required_level = BASE_LEVEL_FOR_ACTION[action]
    if permissions.has_permission(ordinary_level, required_level):
        return AccessDecision(True, "ordinary", scope)
    if action in EXPLICIT_ONLY_ACTIONS:
        return AccessDecision(False, None, scope)
    if scope == "global" and action in AUTOMATIC_MANAGEMENT_ACTIONS:
        return AccessDecision(True, "global_role", scope)
    if scope == "station" and action in AUTOMATIC_MANAGEMENT_ACTIONS:
        return AccessDecision(True, "station", scope)
    if scope == "traversal" and action in {"discover", "traverse"}:
        return AccessDecision(True, "traversal", scope)
    return AccessDecision(False, None, scope)


async def can_perform_action(
    db: AsyncSession,
    user,
    resource_type: str,
    resource_id: uuid.UUID,
    action: DocumentAction,
    include_deleted: bool = False,
) -> bool:
    """Whether a user can perform a specific document action."""
    return (await _decision(db, user, resource_type, resource_id, action, include_deleted)).allowed


async def require_action(
    db: AsyncSession,
    user,
    resource_type: str,
    resource_id: uuid.UUID,
    action: DocumentAction,
    include_deleted: bool = False,
) -> AccessDecision:
    """Require an action, preserving not-found semantics for hidden resources."""
    from app.services import permissions

    decision = await _decision(db, user, resource_type, resource_id, action, include_deleted)
    if decision.allowed:
        return decision
    if not await permissions.resource_exists(db, resource_type, resource_id, include_deleted):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{resource_type.title()} not found")
    view_decision = await _decision(
        db, user, resource_type, resource_id, "view", include_deleted
    )
    if not view_decision.allowed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{resource_type.title()} not found")
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
