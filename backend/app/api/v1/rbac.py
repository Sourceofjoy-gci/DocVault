"""Business RBAC endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models
from app.api.deps import get_current_active_user, get_db
from app.api.v1.users import StationResponse, station_responses
from app.services import rbac, stations
from app.services.sessions import revoke_user_sessions

router = APIRouter(prefix="/rbac", tags=["rbac"])


class PermissionResponse(BaseModel):
    id: str
    permission_key: str
    permission_name: str
    module: str
    description: str


class RoleResponse(BaseModel):
    id: str
    role_name: str
    slug: str
    description: str
    role_level: int
    is_system_role: bool
    permissions: list[str] = Field(default_factory=list)


class UserRoleAssignmentRequest(BaseModel):
    role_slug: str


class UserStationUpdateRequest(BaseModel):
    station_ids: list[str] = Field(default_factory=list)


class UserStationsResponse(BaseModel):
    user_id: str
    station_ids: list[str]
    stations: list[StationResponse]


class RolePermissionUpdateRequest(BaseModel):
    permission_keys: list[str]


class PermissionCheckResponse(BaseModel):
    permission_key: str
    allowed: bool


class CurrentAccessResponse(BaseModel):
    roles: list[str]
    role_slugs: list[str]
    permissions: list[str]


def permission_response(permission) -> PermissionResponse:
    return PermissionResponse(
        id=str(permission.id),
        permission_key=permission.permission_key,
        permission_name=permission.permission_name,
        module=permission.module,
        description=permission.description,
    )


async def role_response(db: AsyncSession, role) -> RoleResponse:
    result = await db.execute(
        select(models.Permission.permission_key)
        .join(models.RolePermission, models.RolePermission.permission_id == models.Permission.id)
        .where(models.RolePermission.role_id == role.id)
        .order_by(models.Permission.permission_key)
    )
    return RoleResponse(
        id=str(role.id),
        role_name=role.role_name,
        slug=role.slug,
        description=role.description,
        role_level=role.role_level,
        is_system_role=role.is_system_role,
        permissions=list(result.scalars().all()),
    )


@router.get("/roles", response_model=list[RoleResponse])
async def list_roles(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """List business roles and their permission keys."""
    await rbac.ensure_default_rbac(db)
    await rbac.require_any_permission(db, user, ["roles.assign", "roles.manage", "users.view"])
    result = await db.execute(select(models.Role).order_by(models.Role.role_level.desc(), models.Role.role_name))
    return [await role_response(db, role) for role in result.scalars().all()]


@router.get("/permissions", response_model=list[PermissionResponse])
async def list_permissions(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """List all business RBAC permissions."""
    await rbac.ensure_default_rbac(db)
    await rbac.require_any_permission(db, user, ["roles.assign", "roles.manage", "users.view"])
    result = await db.execute(select(models.Permission).order_by(models.Permission.module, models.Permission.permission_key))
    return [permission_response(permission) for permission in result.scalars().all()]


@router.get("/matrix", response_model=dict[str, dict[str, bool]])
async def permission_matrix(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Return a role-by-permission boolean matrix."""
    await rbac.ensure_default_rbac(db)
    await rbac.require_any_permission(db, user, ["roles.assign", "roles.manage", "users.view", "audit.view"])
    permissions = [item["permission_key"] for item in rbac.DEFAULT_PERMISSIONS]
    return {
        role.slug: {
            permission_key: permission_key in rbac.ROLE_PERMISSION_KEYS[role.slug]
            for permission_key in permissions
        }
        for role in rbac.DEFAULT_ROLES
    }


@router.get("/me", response_model=CurrentAccessResponse)
async def current_access(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Return the current user's effective business roles and permissions."""
    role_slugs = sorted(await rbac.effective_role_slugs(db, user))
    permissions = sorted(await rbac.effective_permissions(db, user))
    return CurrentAccessResponse(
        roles=[rbac.role_name_for_slug(slug) for slug in role_slugs],
        role_slugs=role_slugs,
        permissions=permissions,
    )


@router.get("/check", response_model=PermissionCheckResponse)
async def check_permission(
    permission_key: str = Query(..., min_length=3),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Check whether the current user has one permission key."""
    return PermissionCheckResponse(
        permission_key=permission_key,
        allowed=await rbac.has_permission(db, user, permission_key),
    )


@router.get("/stations", response_model=list[StationResponse])
async def list_stations(user=Depends(get_current_active_user)):
    """List canonical estate stations available for assignment."""
    return [StationResponse(id=station.slug, label=station.label) for station in stations.STATIONS]


@router.put("/users/{user_id}/stations", response_model=UserStationsResponse)
async def replace_user_stations(
    user_id: uuid.UUID,
    data: UserStationUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Replace all canonical estate-station assignments for an active user."""
    await rbac.require_permission(db, user, "roles.assign")
    target_result = await db.execute(
        select(models.User).where(models.User.id == user_id, models.User.is_active == True)  # noqa: E712
    )
    if not target_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    previous, current = await stations.replace_station_assignments(db, user_id, data.station_ids)
    station_items = station_responses(current)
    station_ids = [station.id for station in station_items]
    await rbac.audit_event(
        db,
        user,
        "station.assignments_replaced",
        "user",
        user_id,
        {
            "previous_stations": sorted(previous),
            "current_stations": sorted(current),
        },
    )
    await db.commit()
    return UserStationsResponse(user_id=str(user_id), station_ids=station_ids, stations=station_items)


@router.post("/users/{user_id}/roles", response_model=CurrentAccessResponse)
async def assign_user_role(
    user_id: uuid.UUID,
    data: UserRoleAssignmentRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Assign a business role to a user."""
    await rbac.require_permission(db, user, "roles.assign")
    _assignment, role, created = await rbac.assign_role_to_user(
        db,
        target_user_id=user_id,
        role_slug=data.role_slug,
        assigned_by=user.id,
    )
    await rbac.audit_event(
        db,
        user,
        "role.assigned",
        "user",
        user_id,
        {"role_slug": role.slug, "role_name": role.role_name, "created": created},
    )
    await db.commit()
    target_result = await db.execute(select(models.User).where(models.User.id == user_id))
    target = target_result.scalar_one()
    return CurrentAccessResponse(
        roles=[rbac.role_name_for_slug(slug) for slug in sorted(await rbac.effective_role_slugs(db, target))],
        role_slugs=sorted(await rbac.effective_role_slugs(db, target)),
        permissions=sorted(await rbac.effective_permissions(db, target)),
    )


@router.delete("/users/{user_id}/roles/{role_slug}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_user_role(
    user_id: uuid.UUID,
    role_slug: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Remove a business role from a user."""
    await rbac.require_permission(db, user, "roles.assign")
    role_name = await rbac.remove_role_from_user(db, target_user_id=user_id, role_slug=role_slug)
    await revoke_user_sessions(db, user_id)
    await rbac.audit_event(
        db,
        user,
        "role.removed",
        "user",
        user_id,
        {"role_slug": role_slug, "role_name": role_name},
    )
    await db.commit()
    return None


@router.patch("/roles/{role_slug}/permissions", response_model=RoleResponse)
async def update_role_permissions(
    role_slug: str,
    data: RolePermissionUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Replace the permission set for a role."""
    await rbac.require_permission(db, user, "roles.manage")
    await rbac.replace_role_permissions(db, role_slug=role_slug, permission_keys=data.permission_keys)
    await rbac.audit_event(
        db,
        user,
        "permission.changed",
        "role",
        None,
        {"role_slug": role_slug, "permission_keys": data.permission_keys},
    )
    await db.commit()
    result = await db.execute(select(models.Role).where(models.Role.slug == role_slug))
    return await role_response(db, result.scalar_one())


@router.get("/access-control-report.csv")
async def export_access_control_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Export users, roles, and effective permissions as CSV."""
    await rbac.require_permission(db, user, "reports.access_control")
    result = await db.execute(select(models.User).order_by(models.User.email))
    rows = []
    for item in result.scalars().all():
        role_slugs = sorted(await rbac.effective_role_slugs(db, item))
        permissions = sorted(await rbac.effective_permissions(db, item))
        rows.append(
            {
                "user_id": str(item.id),
                "email": item.email,
                "display_name": item.display_name,
                "roles": ";".join(rbac.role_name_for_slug(slug) for slug in role_slugs),
                "permissions": ";".join(permissions),
            }
        )
    await rbac.audit_event(db, user, "report.exported", "rbac", None, {"report": "access_control"})
    await db.commit()
    return Response(
        content=rbac.access_control_report_csv(rows),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="access-control-report.csv"'},
    )
