"""Business RBAC policy for estate digitisation."""

from __future__ import annotations

import csv
import io
import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import and_, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models
from app.services import stations


@dataclass(frozen=True)
class RoleDefinition:
    slug: str
    name: str
    description: str
    role_level: int


DEFAULT_ROLES: tuple[RoleDefinition, ...] = (
    RoleDefinition("master", "Master", "Highest business oversight role.", 700),
    RoleDefinition("deputy_master", "Deputy Master", "Operational supervision and assignment.", 600),
    RoleDefinition("assistant_master", "Assistant Master", "Assigned estate-file review and verification.", 500),
    RoleDefinition("records_clerk", "Records Clerk", "Registry metadata and physical file movement.", 300),
    RoleDefinition("estate_examiner", "Estate Examiner", "Assigned content completeness examination.", 400),
    RoleDefinition("system_administrator", "System Administrator", "Technical user, role, and system administration.", 900),
    RoleDefinition("data_capture_officer", "Data Capture Officer", "Estate digitisation data capture.", 200),
)


DEFAULT_PERMISSIONS: tuple[dict[str, str], ...] = (
    {"permission_key": "file.view", "permission_name": "View estate file", "module": "file", "description": "View estate digitisation records."},
    {"permission_key": "file.create", "permission_name": "Create estate file", "module": "file", "description": "Create estate digitisation records."},
    {"permission_key": "file.edit.draft", "permission_name": "Edit draft file", "module": "file", "description": "Edit draft estate records."},
    {"permission_key": "file.edit.returned", "permission_name": "Edit returned file", "module": "file", "description": "Correct returned estate records."},
    {"permission_key": "file.submit_quality_check", "permission_name": "Submit for quality check", "module": "file", "description": "Submit captured records for quality review."},
    {"permission_key": "file.review", "permission_name": "Review estate file", "module": "file", "description": "Review submitted estate records."},
    {"permission_key": "file.return_correction", "permission_name": "Return for correction", "module": "file", "description": "Return estate records with correction remarks."},
    {"permission_key": "file.verify", "permission_name": "Verify estate file", "module": "file", "description": "Mark estate records as verified."},
    {"permission_key": "file.assign", "permission_name": "Assign estate file", "module": "file", "description": "Assign or reassign estate records."},
    {"permission_key": "file.archive", "permission_name": "Archive estate file", "module": "file", "description": "Archive estate records."},
    {"permission_key": "file.comment", "permission_name": "Comment on estate file", "module": "file", "description": "Add management or review comments."},
    {"permission_key": "preliminary.view", "permission_name": "View preliminary documents", "module": "preliminary", "description": "View preliminary document metadata."},
    {"permission_key": "preliminary.edit", "permission_name": "Edit preliminary documents", "module": "preliminary", "description": "Edit preliminary document metadata."},
    {"permission_key": "letters_admin.view", "permission_name": "View letters of administration", "module": "letters_admin", "description": "View letters of administration entries."},
    {"permission_key": "letters_admin.edit", "permission_name": "Edit letters of administration", "module": "letters_admin", "description": "Edit letters of administration entries."},
    {"permission_key": "accounts.view", "permission_name": "View accounts", "module": "accounts", "description": "View accounts checklist details."},
    {"permission_key": "accounts.edit", "permission_name": "Edit accounts", "module": "accounts", "description": "Edit accounts checklist details."},
    {"permission_key": "beneficiary.view", "permission_name": "View beneficiary register", "module": "beneficiary", "description": "View beneficiary register entries."},
    {"permission_key": "beneficiary.edit", "permission_name": "Edit beneficiary register", "module": "beneficiary", "description": "Edit beneficiary register entries."},
    {"permission_key": "document_index.view", "permission_name": "View document index", "module": "document_index", "description": "View document index entries."},
    {"permission_key": "document_index.edit", "permission_name": "Edit document index", "module": "document_index", "description": "Edit document index entries."},
    {"permission_key": "scans.view", "permission_name": "View scanned documents", "module": "scans", "description": "View scanned attachments."},
    {"permission_key": "scans.upload", "permission_name": "Upload scanned documents", "module": "scans", "description": "Upload scanned attachments."},
    {"permission_key": "scans.replace", "permission_name": "Replace scanned documents", "module": "scans", "description": "Replace scanned attachments."},
    {"permission_key": "scans.download", "permission_name": "Download scanned documents", "module": "scans", "description": "Download scanned attachments."},
    {"permission_key": "scans.delete", "permission_name": "Delete scanned documents", "module": "scans", "description": "Delete scanned attachments."},
    {"permission_key": "quality.view", "permission_name": "View quality status", "module": "quality", "description": "View quality check status."},
    {"permission_key": "quality.review", "permission_name": "Review quality", "module": "quality", "description": "Review captured data against physical files."},
    {"permission_key": "quality.verify", "permission_name": "Verify quality", "module": "quality", "description": "Approve digitisation verification."},
    {"permission_key": "quality.return_correction", "permission_name": "Return quality correction", "module": "quality", "description": "Return files for correction."},
    {"permission_key": "reports.view", "permission_name": "View reports", "module": "reports", "description": "View estate digitisation reports."},
    {"permission_key": "reports.export", "permission_name": "Export reports", "module": "reports", "description": "Export estate digitisation reports."},
    {"permission_key": "reports.management", "permission_name": "View management reports", "module": "reports", "description": "View high-level management reports."},
    {"permission_key": "reports.access_control", "permission_name": "Export access-control report", "module": "reports", "description": "Export RBAC report."},
    {"permission_key": "physical_file.view", "permission_name": "View physical file tracking", "module": "physical_file", "description": "View physical file movement records."},
    {"permission_key": "physical_file.update_movement", "permission_name": "Update physical movement", "module": "physical_file", "description": "Update physical file movement metadata."},
    {"permission_key": "users.view", "permission_name": "View users", "module": "users", "description": "View user accounts."},
    {"permission_key": "users.create", "permission_name": "Create users", "module": "users", "description": "Create user accounts."},
    {"permission_key": "users.edit", "permission_name": "Edit users", "module": "users", "description": "Edit user accounts."},
    {"permission_key": "users.deactivate", "permission_name": "Deactivate users", "module": "users", "description": "Deactivate user accounts."},
    {"permission_key": "users.delete", "permission_name": "Permanently delete users", "module": "users", "description": "Permanently delete inactive user accounts."},
    {"permission_key": "roles.assign", "permission_name": "Assign roles", "module": "roles", "description": "Assign and remove user roles."},
    {"permission_key": "roles.manage", "permission_name": "Manage roles", "module": "roles", "description": "Manage role permissions."},
    {"permission_key": "audit.view", "permission_name": "View audit logs", "module": "audit", "description": "View audit logs."},
    {"permission_key": "settings.manage", "permission_name": "Manage settings", "module": "settings", "description": "Manage system configuration."},
)

ALL_APPLICATION_PERMISSION_KEYS = {item["permission_key"] for item in DEFAULT_PERMISSIONS}
SYSTEM_ADMIN_PERMISSION_KEYS = {
    "users.view",
    "users.create",
    "users.edit",
    "users.deactivate",
    "users.delete",
    "roles.assign",
    "roles.manage",
    "audit.view",
    "settings.manage",
    "reports.access_control",
}


VIEW_SECTIONS = {
    "file.view",
    "preliminary.view",
    "letters_admin.view",
    "accounts.view",
    "beneficiary.view",
    "document_index.view",
    "scans.view",
    "scans.download",
    "quality.view",
}

CAPTURE_EDIT_SECTIONS = {
    "file.view",
    "file.create",
    "file.edit.draft",
    "file.edit.returned",
    "file.submit_quality_check",
    "preliminary.view",
    "preliminary.edit",
    "letters_admin.view",
    "letters_admin.edit",
    "accounts.view",
    "accounts.edit",
    "beneficiary.view",
    "beneficiary.edit",
    "document_index.view",
    "document_index.edit",
    "scans.view",
    "scans.upload",
    "scans.replace",
    "scans.download",
    "quality.view",
}

ROLE_PERMISSION_KEYS: dict[str, set[str]] = {
    "master": VIEW_SECTIONS
    | {
        "reports.view",
        "reports.export",
        "reports.management",
        "audit.view",
        "file.comment",
    },
    "deputy_master": VIEW_SECTIONS
    | {
        "file.review",
        "file.return_correction",
        "file.assign",
        "quality.review",
        "quality.return_correction",
        "reports.view",
        "reports.export",
        "audit.view",
        "file.comment",
    },
    "assistant_master": VIEW_SECTIONS
    | {
        "file.review",
        "file.return_correction",
        "file.verify",
        "quality.review",
        "quality.verify",
        "quality.return_correction",
        "reports.view",
        "file.comment",
    },
    "records_clerk": {
        "file.view",
        "file.create",
        "file.edit.draft",
        "file.edit.returned",
        "document_index.view",
        "document_index.edit",
        "scans.view",
        "scans.upload",
        "scans.download",
        "physical_file.view",
        "physical_file.update_movement",
        "reports.view",
    },
    "estate_examiner": VIEW_SECTIONS
    | {
        "file.review",
        "file.return_correction",
        "quality.review",
        "quality.return_correction",
        "reports.view",
        "file.comment",
    },
    "system_administrator": SYSTEM_ADMIN_PERMISSION_KEYS,
    "data_capture_officer": CAPTURE_EDIT_SECTIONS,
}

LEGACY_ROLE_MAP = {
    "admin": {"system_administrator"},
    "editor": {"data_capture_officer"},
    "viewer": set(),
}

ALL_RECORD_ROLES = {"master", "deputy_master"}
ASSIGNED_RECORD_ROLES = {"assistant_master", "estate_examiner"}
OWN_OR_ASSIGNED_RECORD_ROLES = {"data_capture_officer", "records_clerk"}


def role_name_for_slug(slug: str) -> str:
    for role in DEFAULT_ROLES:
        if role.slug == slug:
            return role.name
    return slug.replace("_", " ").title()


async def ensure_default_rbac(db: AsyncSession) -> None:
    """Create default roles, permissions, and role grants if missing."""
    changed = False
    created_role_slugs: set[str] = set()
    permission_result = await db.execute(select(models.Permission))
    permissions_by_key = {item.permission_key: item for item in permission_result.scalars().all()}

    for permission_data in DEFAULT_PERMISSIONS:
        if permission_data["permission_key"] not in permissions_by_key:
            permission = models.Permission(**permission_data)
            db.add(permission)
            permissions_by_key[permission.permission_key] = permission
            changed = True

    role_result = await db.execute(select(models.Role))
    roles_by_slug = {item.slug: item for item in role_result.scalars().all()}
    for role_data in DEFAULT_ROLES:
        if role_data.slug not in roles_by_slug:
            role = models.Role(
                role_name=role_data.name,
                slug=role_data.slug,
                description=role_data.description,
                role_level=role_data.role_level,
                is_system_role=True,
            )
            db.add(role)
            roles_by_slug[role.slug] = role
            created_role_slugs.add(role.slug)
            changed = True

    if changed:
        await db.flush()

    permission_result = await db.execute(select(models.Permission))
    permissions_by_key = {item.permission_key: item for item in permission_result.scalars().all()}
    role_result = await db.execute(select(models.Role))
    roles_by_slug = {item.slug: item for item in role_result.scalars().all()}
    role_permission_result = await db.execute(select(models.RolePermission))
    existing_pairs = {
        (item.role_id, item.permission_id)
        for item in role_permission_result.scalars().all()
    }
    # Defaults are bootstrap data, not an authorization reconciler. Re-applying
    # them on every request would silently undo operator revocations.
    for role_slug in created_role_slugs:
        permission_keys = ROLE_PERMISSION_KEYS[role_slug]
        role = roles_by_slug[role_slug]
        for permission_key in permission_keys:
            permission = permissions_by_key[permission_key]
            pair = (role.id, permission.id)
            if pair not in existing_pairs:
                db.add(models.RolePermission(role_id=role.id, permission_id=permission.id))
                existing_pairs.add(pair)
                changed = True

    if changed:
        await db.commit()


async def explicit_role_slugs(db: AsyncSession, user_id: uuid.UUID) -> set[str]:
    result = await db.execute(
        select(models.Role.slug)
        .join(models.UserRole, models.UserRole.role_id == models.Role.id)
        .where(models.UserRole.user_id == user_id)
    )
    return set(result.scalars().all())


async def effective_role_slugs(db: AsyncSession, user) -> set[str]:
    await ensure_default_rbac(db)
    explicit = await explicit_role_slugs(db, user.id)
    if getattr(user, "role", "") == "admin":
        return explicit | {"system_administrator"}
    if explicit:
        return explicit
    return set(LEGACY_ROLE_MAP.get(getattr(user, "role", ""), set()))


async def effective_permissions(db: AsyncSession, user) -> set[str]:
    await ensure_default_rbac(db)
    roles = await effective_role_slugs(db, user)
    if not roles:
        return set()
    result = await db.execute(
        select(models.Permission.permission_key)
        .join(models.RolePermission, models.RolePermission.permission_id == models.Permission.id)
        .join(models.Role, models.Role.id == models.RolePermission.role_id)
        .where(models.Role.slug.in_(roles))
    )
    return set(result.scalars().all())


async def has_permission(db: AsyncSession, user, permission_key: str) -> bool:
    permissions = await effective_permissions(db, user)
    return permission_key in permissions


async def require_permission(db: AsyncSession, user, permission_key: str) -> None:
    if not await has_permission(db, user, permission_key):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")


async def require_any_permission(db: AsyncSession, user, permission_keys: Iterable[str]) -> None:
    permissions = await effective_permissions(db, user)
    if not any(permission in permissions for permission in permission_keys):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")


async def can_access_estate_file(
    db: AsyncSession,
    user,
    estate_file,
    permission_key: str,
) -> bool:
    roles = await effective_role_slugs(db, user)
    if permission_key == "file.view":
        if roles & {"system_administrator", "master", "deputy_master"}:
            return True
        if "assistant_master" in roles and await stations.estate_matches_user_stations(db, user.id, estate_file):
            return True

    permissions = await effective_permissions(db, user)
    if permission_key not in permissions:
        return False

    if roles & ALL_RECORD_ROLES:
        return True

    if roles & ASSIGNED_RECORD_ROLES:
        return getattr(estate_file, "assigned_to_id", None) == user.id

    if roles & OWN_OR_ASSIGNED_RECORD_ROLES:
        return estate_file.created_by_id == user.id or getattr(estate_file, "assigned_to_id", None) == user.id

    return False


async def require_estate_file_access(db: AsyncSession, user, estate_file, permission_key: str) -> None:
    if not await can_access_estate_file(db, user, estate_file, permission_key):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")


async def can_edit_estate_file(db: AsyncSession, user, estate_file) -> bool:
    status_value = (estate_file.digitisation_status or "").lower()
    if status_value == "verified":
        return False
    if status_value == "draft":
        return await can_access_estate_file(db, user, estate_file, "file.edit.draft")
    if status_value in {"needs_correction", "returned_for_correction"}:
        return await can_access_estate_file(db, user, estate_file, "file.edit.returned")
    if status_value in {"captured", "submitted_quality_check", "reviewed"}:
        roles = await effective_role_slugs(db, user)
        if estate_file.created_by_id != user.id and not roles & ALL_RECORD_ROLES:
            return False
        return await can_access_estate_file(db, user, estate_file, "file.edit.draft") or await can_access_estate_file(
            db,
            user,
            estate_file,
            "file.edit.returned",
        )
    return False


async def require_estate_file_edit(db: AsyncSession, user, estate_file) -> None:
    if not await can_edit_estate_file(db, user, estate_file):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to edit this estate file")


def assert_user_can_verify(user, estate_file) -> None:
    if estate_file.created_by_id == user.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The user who captured an estate file cannot verify their own record",
        )


async def audit_event(
    db: AsyncSession,
    user,
    action: str,
    resource_type: str,
    resource_id,
    metadata: dict | None = None,
) -> None:
    db.add(
        models.AuditEntry(
            user_id=getattr(user, "id", None),
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_=metadata or {},
        )
    )


async def assign_role_to_user(
    db: AsyncSession,
    *,
    target_user_id: uuid.UUID,
    role_slug: str,
    assigned_by: uuid.UUID,
):
    await ensure_default_rbac(db)
    role_result = await db.execute(select(models.Role).where(models.Role.slug == role_slug))
    role = role_result.scalar_one_or_none()
    if not role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Role not found")

    user_result = await db.execute(
        select(models.User).where(
            and_(models.User.id == target_user_id, models.User.is_active == True)  # noqa: E712
        )
    )
    if not user_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    existing_result = await db.execute(
        select(models.UserRole).where(
            and_(models.UserRole.user_id == target_user_id, models.UserRole.role_id == role.id)
        )
    )
    existing = existing_result.scalar_one_or_none()
    if existing:
        return existing, role, False

    user_role = models.UserRole(user_id=target_user_id, role_id=role.id, assigned_by=assigned_by)
    db.add(user_role)
    await db.flush()
    return user_role, role, True


async def remove_role_from_user(db: AsyncSession, *, target_user_id: uuid.UUID, role_slug: str) -> str:
    await ensure_default_rbac(db)
    role_result = await db.execute(select(models.Role).where(models.Role.slug == role_slug))
    role = role_result.scalar_one_or_none()
    if not role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Role not found")
    result = await db.execute(
        select(models.UserRole).where(
            and_(models.UserRole.user_id == target_user_id, models.UserRole.role_id == role.id)
        )
    )
    user_role = result.scalar_one_or_none()
    if not user_role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User role assignment not found")
    await db.delete(user_role)
    return role.role_name


async def replace_role_permissions(db: AsyncSession, *, role_slug: str, permission_keys: list[str]) -> None:
    await ensure_default_rbac(db)
    role_result = await db.execute(select(models.Role).where(models.Role.slug == role_slug))
    role = role_result.scalar_one_or_none()
    if not role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Role not found")

    permission_result = await db.execute(select(models.Permission).where(models.Permission.permission_key.in_(permission_keys)))
    permissions = list(permission_result.scalars().all())
    found_keys = {permission.permission_key for permission in permissions}
    missing = sorted(set(permission_keys) - found_keys)
    if missing:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown permission keys: {', '.join(missing)}")

    await db.execute(delete(models.RolePermission).where(models.RolePermission.role_id == role.id))
    for permission in permissions:
        db.add(models.RolePermission(role_id=role.id, permission_id=permission.id))


def access_control_report_csv(rows: list[dict[str, str]]) -> str:
    from app.services.csv_security import safe_csv_cell

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["user_id", "email", "display_name", "roles", "permissions"])
    writer.writeheader()
    writer.writerows(
        {key: safe_csv_cell(value) for key, value in row.items()}
        for row in rows
    )
    return output.getvalue()
