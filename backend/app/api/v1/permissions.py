"""Permission and sharing endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy import and_, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user, is_records_administrator
import app.models as models
from app.services.permissions import (
    PERMISSION_RANK,
    VALID_PERMISSION_LEVELS,
    VALID_RESOURCE_TYPES,
    VALID_SUBJECT_TYPES,
    normalize_permission,
    require_action,
)

router = APIRouter(prefix="/permissions", tags=["permissions"])


class PermissionGrantRequest(BaseModel):
    subject_type: str
    subject_id: uuid.UUID
    resource_type: str
    resource_id: uuid.UUID
    permission_level: str

    @field_validator("subject_type")
    @classmethod
    def validate_subject_type(cls, value: str) -> str:
        normalized = value.lower().strip()
        if normalized not in VALID_SUBJECT_TYPES:
            raise ValueError("subject_type must be one of: group, user")
        return normalized

    @field_validator("resource_type")
    @classmethod
    def validate_resource_type(cls, value: str) -> str:
        normalized = value.lower().strip()
        if normalized not in VALID_RESOURCE_TYPES:
            raise ValueError("resource_type must be one of: file, folder, workspace")
        return normalized

    @field_validator("permission_level")
    @classmethod
    def validate_permission_level(cls, value: str) -> str:
        normalized = value.lower().strip()
        if normalized not in VALID_PERMISSION_LEVELS:
            raise ValueError("permission_level is not supported")
        return normalized


class PermissionResponse(BaseModel):
    id: str
    subject_type: str
    subject_id: str
    resource_type: str
    resource_id: str
    permission_level: str
    granted_by: str
    created_at: str


class CreateGroupRequest(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Group name cannot be empty")
        return name


class GroupResponse(BaseModel):
    id: str
    name: str
    created_by_id: str
    created_at: str


class AddGroupMemberRequest(BaseModel):
    user_id: uuid.UUID


class GroupMemberResponse(BaseModel):
    id: str
    group_id: str
    user_id: str
    added_by_id: str
    created_at: str
    email: str | None = None
    display_name: str | None = None


def _permission_response(permission) -> PermissionResponse:
    return PermissionResponse(
        id=str(permission.id),
        subject_type=permission.subject_type,
        subject_id=str(permission.subject_id),
        resource_type=permission.resource_type,
        resource_id=str(permission.resource_id),
        permission_level=permission.permission_level,
        granted_by=str(permission.granted_by_id),
        created_at=permission.created_at.isoformat(),
    )


async def _subject_exists(db: AsyncSession, subject_type: str, subject_id: uuid.UUID) -> bool:
    if subject_type == "user":
        result = await db.execute(
            select(models.User).where(
                and_(models.User.id == subject_id, models.User.is_active == True)  # noqa: E712
            )
        )
        return result.scalar_one_or_none() is not None

    result = await db.execute(select(models.Group).where(models.Group.id == subject_id))
    return result.scalar_one_or_none() is not None


async def _audit_permission_change(db: AsyncSession, user, action: str, permission) -> None:
    if not hasattr(models, "AuditEntry"):
        return
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action=action,
            resource_type=permission.resource_type,
            resource_id=permission.resource_id,
            metadata_={
                "permission_id": str(permission.id),
                "subject_type": permission.subject_type,
                "subject_id": str(permission.subject_id),
                "permission_level": permission.permission_level,
            },
        )
    )


async def _get_group_for_management(db: AsyncSession, group_id: uuid.UUID, user):
    result = await db.execute(select(models.Group).where(models.Group.id == group_id))
    group = result.scalar_one_or_none()
    if not group:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")
    if group.created_by_id != user.id and not await is_records_administrator(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the group creator or an admin can manage this group")
    return group


@router.post("", response_model=PermissionResponse, status_code=status.HTTP_201_CREATED)
async def grant_permission(
    data: PermissionGrantRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Grant or update a user/group permission on a workspace, folder, or file."""
    decision = await require_action(db, user, data.resource_type, data.resource_id, "share")
    permission_level = normalize_permission(data.permission_level)
    if (
        decision.source != "ordinary"
        and PERMISSION_RANK[permission_level] > PERMISSION_RANK["downloader"]
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Automatic role access may grant only viewer, commenter, or downloader permissions",
        )

    if not await _subject_exists(db, data.subject_type, data.subject_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subject not found")

    existing_result = await db.execute(
        select(models.ResourcePermission).where(
            and_(
                models.ResourcePermission.subject_type == data.subject_type,
                models.ResourcePermission.subject_id == data.subject_id,
                models.ResourcePermission.resource_type == data.resource_type,
                models.ResourcePermission.resource_id == data.resource_id,
            )
        )
    )
    permission = existing_result.scalar_one_or_none()
    if permission:
        permission.permission_level = permission_level
        permission.granted_by_id = user.id
        audit_action = "permission.update"
    else:
        permission = models.ResourcePermission(
            subject_type=data.subject_type,
            subject_id=data.subject_id,
            resource_type=data.resource_type,
            resource_id=data.resource_id,
            permission_level=permission_level,
            granted_by_id=user.id,
        )
        db.add(permission)
        await db.flush()
        audit_action = "permission.grant"

    await _audit_permission_change(db, user, audit_action, permission)
    await db.commit()
    await db.refresh(permission)
    return _permission_response(permission)


@router.get("/{resource_type}/{resource_id}", response_model=list[PermissionResponse])
async def list_resource_permissions(
    resource_type: str,
    resource_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """List direct grants on a resource."""
    if resource_type not in VALID_RESOURCE_TYPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unsupported resource_type")

    await require_action(db, user, resource_type, resource_id, "share")
    result = await db.execute(
        select(models.ResourcePermission).where(
            and_(
                models.ResourcePermission.resource_type == resource_type,
                models.ResourcePermission.resource_id == resource_id,
            )
        )
    )
    return [_permission_response(permission) for permission in result.scalars().all()]


@router.get("/groups", response_model=list[GroupResponse])
async def list_groups(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """List groups available for share dialogs."""
    query = select(models.Group)
    if not await is_records_administrator(db, user):
        query = query.where(
            models.Group.id.in_(
                select(models.GroupMember.group_id).where(models.GroupMember.user_id == user.id)
            )
            | (models.Group.created_by_id == user.id)
        )
    result = await db.execute(query.order_by(models.Group.name))
    return [
        GroupResponse(
            id=str(group.id),
            name=group.name,
            created_by_id=str(group.created_by_id),
            created_at=group.created_at.isoformat(),
        )
        for group in result.scalars().all()
    ]


@router.delete("/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_permission(
    permission_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Revoke a direct permission grant."""
    result = await db.execute(
        select(models.ResourcePermission).where(models.ResourcePermission.id == permission_id)
    )
    permission = result.scalar_one_or_none()
    if not permission:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Permission not found")

    await require_action(db, user, permission.resource_type, permission.resource_id, "share")
    await _audit_permission_change(db, user, "permission.revoke", permission)
    await db.delete(permission)
    await db.commit()
    return None


@router.post("/groups", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
async def create_group(
    data: CreateGroupRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Create a reusable user group for permission grants."""
    group = models.Group(name=data.name, created_by_id=user.id)
    db.add(group)
    await db.commit()
    await db.refresh(group)
    return GroupResponse(
        id=str(group.id),
        name=group.name,
        created_by_id=str(group.created_by_id),
        created_at=group.created_at.isoformat(),
    )


@router.get("/groups/{group_id}/members", response_model=list[GroupMemberResponse])
async def list_group_members(
    group_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """List members in a managed group."""
    await _get_group_for_management(db, group_id, user)
    result = await db.execute(
        select(models.GroupMember, models.User)
        .join(models.User, models.User.id == models.GroupMember.user_id)
        .where(models.GroupMember.group_id == group_id)
        .order_by(models.User.display_name, models.User.email)
    )
    return [
        GroupMemberResponse(
            id=str(member.id),
            group_id=str(member.group_id),
            user_id=str(member.user_id),
            added_by_id=str(member.added_by_id),
            created_at=member.created_at.isoformat(),
            email=member_user.email,
            display_name=member_user.display_name,
        )
        for member, member_user in result.all()
    ]


@router.post("/groups/{group_id}/members", status_code=status.HTTP_201_CREATED)
async def add_group_member(
    group_id: uuid.UUID,
    data: AddGroupMemberRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Add a user to a group."""
    await _get_group_for_management(db, group_id, user)

    user_result = await db.execute(
        select(models.User).where(
            and_(models.User.id == data.user_id, models.User.is_active == True)  # noqa: E712
        )
    )
    if not user_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    existing_result = await db.execute(
        select(models.GroupMember).where(
            and_(
                models.GroupMember.group_id == group_id,
                models.GroupMember.user_id == data.user_id,
            )
        )
    )
    if existing_result.scalar_one_or_none():
        return {"message": "User already belongs to group"}

    db.add(models.GroupMember(group_id=group_id, user_id=data.user_id, added_by_id=user.id))
    await db.commit()
    return {"message": "User added to group"}


@router.delete("/groups/{group_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_group_member(
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Remove a user from a managed group."""
    await _get_group_for_management(db, group_id, user)
    result = await db.execute(
        select(models.GroupMember).where(
            and_(
                models.GroupMember.group_id == group_id,
                models.GroupMember.user_id == user_id,
            )
        )
    )
    membership = result.scalar_one_or_none()
    if not membership:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group member not found")

    await db.delete(membership)
    await db.commit()
    return None


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(
    group_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Delete a managed group and remove its direct grants."""
    group = await _get_group_for_management(db, group_id, user)
    await db.execute(
        delete(models.ResourcePermission).where(
            and_(
                models.ResourcePermission.subject_type == "group",
                models.ResourcePermission.subject_id == group_id,
            )
        )
    )
    await db.execute(delete(models.WorkspaceMember).where(models.WorkspaceMember.group_id == group_id))
    await db.execute(delete(models.GroupMember).where(models.GroupMember.group_id == group_id))
    await db.delete(group)
    await db.commit()
    return None
