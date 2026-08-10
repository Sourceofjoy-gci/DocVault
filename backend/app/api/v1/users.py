"""User management endpoints."""

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models
from app.api.deps import get_db, get_current_active_user
from app.core import hash_password
from app.models import User
from app.services import rbac, stations
from app.services.sessions import revoke_user_sessions

router = APIRouter(prefix="/users", tags=["users"])


class StationResponse(BaseModel):
    id: str
    label: str


class UserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    is_active: bool
    roles: list[str] = Field(default_factory=list)
    role_slugs: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    station_ids: list[str] = Field(default_factory=list)
    stations: list[StationResponse] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    display_name: str | None = None


def station_responses(station_ids: set[str]) -> list[StationResponse]:
    return [
        StationResponse(id=station.slug, label=station.label)
        for station in stations.STATIONS
        if station.slug in station_ids
    ]


class AdminUserCreate(BaseModel):
    email: EmailStr
    password: str
    display_name: str | None = None
    role_slugs: list[str] = Field(default_factory=list)

    @field_validator("password")
    @classmethod
    def password_min_length(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("Password must be at least 8 characters")
        return value


class AdminUserUpdate(BaseModel):
    email: EmailStr | None = None
    display_name: str | None = None
    is_active: bool | None = None


class AdminPasswordReset(BaseModel):
    new_password: str

    @field_validator("new_password")
    @classmethod
    def password_min_length(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("Password must be at least 8 characters")
        return value


class UserListResponse(BaseModel):
    users: list[UserResponse]
    total: int


class AdminUserSummary(BaseModel):
    total: int
    active: int
    inactive: int
    admins: int
    editors: int
    viewers: int


async def user_response(db: AsyncSession, user: User) -> UserResponse:
    role_slugs = sorted(await rbac.effective_role_slugs(db, user))
    station_ids = await stations.assigned_station_ids(db, user.id)
    station_items = station_responses(station_ids)
    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
        roles=[rbac.role_name_for_slug(slug) for slug in role_slugs],
        role_slugs=role_slugs,
        permissions=sorted(await rbac.effective_permissions(db, user)),
        station_ids=[station.id for station in station_items],
        stations=station_items,
    )


async def _query_has_rows(db: AsyncSession, query) -> bool:
    result = await db.execute(query.limit(1))
    return result.scalar_one_or_none() is not None


async def _permanent_delete_blockers(db: AsyncSession, user_id: UUID) -> list[str]:
    checks = [
        ("workspaces", select(models.Workspace.id).where(models.Workspace.owner_id == user_id)),
        ("folders", select(models.Folder.id).where(models.Folder.created_by_id == user_id)),
        ("files", select(models.FileRecord.id).where(models.FileRecord.uploaded_by == user_id)),
        ("file versions", select(models.FileVersion.id).where(models.FileVersion.created_by_id == user_id)),
        ("estate files", select(models.EstateFile.id).where(models.EstateFile.created_by_id == user_id)),
        ("groups", select(models.Group.id).where(models.Group.created_by_id == user_id)),
        ("legal holds", select(models.LegalHold.id).where(models.LegalHold.placed_by_id == user_id)),
    ]
    blockers: list[str] = []
    for label, query in checks:
        if await _query_has_rows(db, query):
            blockers.append(label)
    return blockers


async def _cleanup_user_account_records(db: AsyncSession, user_id: UUID) -> None:
    target_webhook_ids = select(models.WebhookEndpoint.id).where(models.WebhookEndpoint.user_id == user_id)
    target_backup_ids = select(models.BackupJob.id).where(models.BackupJob.requested_by_id == user_id)

    await db.execute(update(models.AuditEntry).where(models.AuditEntry.user_id == user_id).values(user_id=None))
    await db.execute(update(models.UserRole).where(models.UserRole.assigned_by == user_id).values(assigned_by=None))
    await db.execute(update(models.Notification).where(models.Notification.actor_id == user_id).values(actor_id=None))
    await db.execute(
        update(models.DispositionRecord)
        .where(models.DispositionRecord.requested_by_id == user_id)
        .values(requested_by_id=None)
    )
    await db.execute(
        update(models.DispositionRecord)
        .where(models.DispositionRecord.approved_by_id == user_id)
        .values(approved_by_id=None)
    )
    await db.execute(
        update(models.DispositionRecord)
        .where(models.DispositionRecord.rejected_by_id == user_id)
        .values(rejected_by_id=None)
    )
    await db.execute(
        update(models.DispositionRecord)
        .where(models.DispositionRecord.completed_by_id == user_id)
        .values(completed_by_id=None)
    )
    await db.execute(
        update(models.EstateFile)
        .where(models.EstateFile.updated_by_id == user_id)
        .values(updated_by_id=None)
    )
    await db.execute(
        update(models.EstateFile)
        .where(models.EstateFile.assigned_to_id == user_id)
        .values(assigned_to_id=None)
    )
    await db.execute(
        update(models.EstateFile)
        .where(models.EstateFile.reviewed_by_id == user_id)
        .values(reviewed_by_id=None)
    )
    await db.execute(
        update(models.EstateFile)
        .where(models.EstateFile.verified_by_id == user_id)
        .values(verified_by_id=None)
    )
    await db.execute(
        update(models.BackupJob)
        .where(models.BackupJob.source_backup_id.in_(target_backup_ids))
        .values(source_backup_id=None)
    )

    await db.execute(delete(models.WebhookDelivery).where(models.WebhookDelivery.webhook_id.in_(target_webhook_ids)))
    await db.execute(delete(models.SyncEvent).where(models.SyncEvent.user_id == user_id))
    await db.execute(delete(models.UserRole).where(models.UserRole.user_id == user_id))
    await db.execute(delete(models.UserAccessScope).where(models.UserAccessScope.user_id == user_id))
    await db.execute(delete(models.ApiToken).where(models.ApiToken.user_id == user_id))
    await db.execute(delete(models.SavedSearch).where(models.SavedSearch.user_id == user_id))
    await db.execute(delete(models.FileStar).where(models.FileStar.user_id == user_id))
    await db.execute(delete(models.Comment).where(models.Comment.author_id == user_id))
    await db.execute(delete(models.Notification).where(models.Notification.user_id == user_id))
    await db.execute(delete(models.WebhookEndpoint).where(models.WebhookEndpoint.user_id == user_id))
    await db.execute(delete(models.SyncDevice).where(models.SyncDevice.user_id == user_id))
    await db.execute(delete(models.UploadSession).where(models.UploadSession.created_by_id == user_id))
    await db.execute(delete(models.UploadRequest).where(models.UploadRequest.created_by_id == user_id))
    await db.execute(delete(models.IndexingJob).where(models.IndexingJob.created_by_id == user_id))
    await db.execute(delete(models.DataProtectionPolicy).where(models.DataProtectionPolicy.created_by_id == user_id))
    await db.execute(delete(models.StorageQuota).where(models.StorageQuota.created_by_id == user_id))
    await db.execute(delete(models.ImportExportJob).where(models.ImportExportJob.created_by_id == user_id))
    await db.execute(delete(models.BackupJob).where(models.BackupJob.requested_by_id == user_id))
    await db.execute(delete(models.ResourcePermission).where(models.ResourcePermission.granted_by_id == user_id))
    await db.execute(
        delete(models.ResourcePermission).where(
            models.ResourcePermission.subject_type == "user",
            models.ResourcePermission.subject_id == user_id,
        )
    )
    await db.execute(delete(models.WorkspaceMember).where(models.WorkspaceMember.user_id == user_id))
    await db.execute(delete(models.WorkspaceMember).where(models.WorkspaceMember.created_by_id == user_id))
    await db.execute(delete(models.GroupMember).where(models.GroupMember.user_id == user_id))
    await db.execute(delete(models.GroupMember).where(models.GroupMember.added_by_id == user_id))


@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_active_user), db: AsyncSession = Depends(get_db)):
    return await user_response(db, user)


@router.patch("/me", response_model=UserResponse)
async def update_me(data: UserUpdate, user: User = Depends(get_current_active_user), db: AsyncSession = Depends(get_db)):
    if data.display_name is not None:
        user.display_name = data.display_name
    await db.commit()
    await db.refresh(user)
    return await user_response(db, user)


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: AdminUserCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    await rbac.require_permission(db, current_user, "users.create")
    if data.role_slugs:
        await rbac.require_permission(db, current_user, "roles.assign")
    result = await db.execute(select(User).where(User.email == data.email))
    if result.scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        display_name=data.display_name or data.email.split("@")[0],
        role="viewer",
    )
    db.add(user)
    await db.flush()
    for role_slug in data.role_slugs:
        await rbac.assign_role_to_user(
            db,
            target_user_id=user.id,
            role_slug=role_slug,
            assigned_by=current_user.id,
        )
    await rbac.audit_event(db, current_user, "user.created", "user", user.id, {"email": user.email})
    await db.commit()
    await db.refresh(user)
    return await user_response(db, user)


@router.get("", response_model=UserListResponse)
async def list_users(
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    await rbac.require_permission(db, user, "users.view")
    result = await db.execute(select(User))
    users = result.scalars().all()
    return UserListResponse(
        users=[await user_response(db, u) for u in users],
        total=len(users),
    )


@router.get("/search", response_model=UserListResponse)
async def search_users(
    q: str = Query("", max_length=120),
    limit: int = Query(20, ge=1, le=50),
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Search active users for share dialogs without exposing admin-only user management."""
    term = q.strip()
    query = select(User).where(User.is_active == True)  # noqa: E712
    if term:
        pattern = f"%{term}%"
        query = query.where(
            or_(
                User.email.ilike(pattern),
                User.display_name.ilike(pattern),
            )
        )
    query = query.where(User.id != user.id).order_by(User.display_name, User.email).limit(limit)
    result = await db.execute(query)
    users = result.scalars().all()
    return UserListResponse(
        users=[
            UserResponse(
                id=str(u.id),
                email=u.email,
                display_name=u.display_name,
                role=u.role,
                is_active=u.is_active,
            )
            for u in users
        ],
        total=len(users),
    )


@router.get("/admin-summary", response_model=AdminUserSummary)
async def admin_summary(
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    await rbac.require_permission(db, user, "users.view")
    result = await db.execute(select(User))
    users = result.scalars().all()
    return AdminUserSummary(
        total=len(users),
        active=sum(1 for item in users if item.is_active),
        inactive=sum(1 for item in users if not item.is_active),
        admins=sum(1 for item in users if item.role == "admin"),
        editors=sum(1 for item in users if item.role == "editor"),
        viewers=sum(1 for item in users if item.role == "viewer"),
    )


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID,
    data: AdminUserUpdate,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    await rbac.require_permission(db, user, "users.edit")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    previous = {"email": target.email, "display_name": target.display_name, "is_active": target.is_active}
    if data.email is not None and data.email != target.email:
        existing_result = await db.execute(
            select(User).where(User.email == data.email, User.id != target.id)
        )
        if existing_result.scalar_one_or_none():
            raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
        target.email = str(data.email)
    if data.display_name is not None:
        target.display_name = data.display_name
    if data.is_active is not None:
        target.is_active = data.is_active
        if previous["is_active"] and not target.is_active:
            await revoke_user_sessions(db, target.id)
    await rbac.audit_event(
        db,
        user,
        "user.updated",
        "user",
        target.id,
        {
            "previous": previous,
            "current": {
                "email": target.email,
                "display_name": target.display_name,
                "is_active": target.is_active,
            },
        },
    )
    await db.commit()
    await db.refresh(target)
    return await user_response(db, target)


@router.post("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_user_password(
    user_id: UUID,
    data: AdminPasswordReset,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    await rbac.require_permission(db, user, "users.edit")
    if user_id == user.id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Administrators cannot reset their own password through this endpoint",
        )

    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    target.password_hash = hash_password(data.new_password)
    await revoke_user_sessions(db, target.id)
    await rbac.audit_event(
        db,
        user,
        "user.password_reset",
        "user",
        target.id,
        {"email": target.email},
    )
    await db.commit()


@router.delete("/{user_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
async def permanently_delete_user(
    user_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    await rbac.require_permission(db, user, "users.delete")
    if user_id == user.id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Administrators cannot permanently delete their own account",
        )

    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if target.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Deactivate the user before permanent deletion")

    blockers = await _permanent_delete_blockers(db, user_id)
    if blockers:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Transfer or delete owned records before permanently deleting this user: {', '.join(blockers)}",
        )

    await rbac.audit_event(
        db,
        user,
        "user.permanently_deleted",
        "user",
        target.id,
        {"email": target.email, "display_name": target.display_name},
    )
    await _cleanup_user_account_records(db, user_id)
    await db.delete(target)
    await db.commit()


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UUID,
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    await rbac.require_permission(db, user, "users.deactivate")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    target.is_active = False
    await revoke_user_sessions(db, target.id)
    await rbac.audit_event(db, user, "user.deactivated", "user", target.id, {"email": target.email})
    await db.commit()
