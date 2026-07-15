"""File lifecycle and version retention endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
import app.models as models
from app.services.permissions import require_permission
from app.services.governance import (
    file_workspace_id,
    has_active_legal_hold,
    is_quarantine_managed,
)

router = APIRouter(prefix="/lifecycle", tags=["lifecycle"])

VALID_STATES = {
    "uploaded",
    "scanning",
    "quarantined",
    "stored",
    "ocr_pending",
    "indexed",
    "active",
    "locked",
    "archived",
    "on_legal_hold",
    "in_trash",
    "disposed",
}

ALLOWED_TRANSITIONS = {
    "uploaded": {"scanning", "stored", "active"},
    "scanning": {"quarantined", "stored", "active"},
    "quarantined": {"scanning", "disposed"},
    "stored": {"ocr_pending", "indexed", "active", "archived"},
    "ocr_pending": {"indexed", "active", "archived"},
    "indexed": {"active", "archived"},
    "active": {"locked", "archived", "on_legal_hold", "in_trash"},
    "locked": {"active", "archived"},
    "archived": {"active", "disposed"},
    "on_legal_hold": {"active", "archived"},
    "in_trash": {"active", "disposed"},
    "disposed": set(),
}


class LifecycleResponse(BaseModel):
    file_id: str
    lifecycle_state: str
    retention_category_id: str | None
    version_retention_count: int | None
    version_retention_days: int | None
    current_version_id: str | None


class UpdateLifecycleState(BaseModel):
    state: str

    @field_validator("state")
    @classmethod
    def validate_state(cls, value: str) -> str:
        state = value.strip().lower()
        if state not in VALID_STATES:
            raise ValueError("Unsupported lifecycle state")
        return state


class UpdateRetentionPolicy(BaseModel):
    retention_category_id: uuid.UUID | None = None
    version_retention_count: int | None = Field(default=None, ge=1, le=1000)
    version_retention_days: int | None = Field(default=None, ge=1, le=36500)


class PruneVersionsResponse(BaseModel):
    file_id: str
    pruned_count: int
    retained_version_ids: list[str]


def _lifecycle_response(file_record) -> LifecycleResponse:
    return LifecycleResponse(
        file_id=str(file_record.id),
        lifecycle_state=getattr(file_record, "lifecycle_state", "active"),
        retention_category_id=str(file_record.retention_category_id) if file_record.retention_category_id else None,
        version_retention_count=file_record.version_retention_count,
        version_retention_days=file_record.version_retention_days,
        current_version_id=str(file_record.current_version_id) if file_record.current_version_id else None,
    )


async def _get_file(db: AsyncSession, file_id: uuid.UUID, *, for_update: bool = False):
    query = select(models.FileRecord).where(models.FileRecord.id == file_id)
    if for_update:
        query = query.with_for_update()
    result = await db.execute(query)
    file_record = result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return file_record


@router.get("/files/{file_id}", response_model=LifecycleResponse)
async def get_file_lifecycle(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Get lifecycle state and version retention settings for a file."""
    file_record = await _get_file(db, file_id)
    await require_permission(db, user, "file", file_record.id, "viewer", include_deleted=True)
    return _lifecycle_response(file_record)


@router.patch("/files/{file_id}/state", response_model=LifecycleResponse)
async def update_file_lifecycle_state(
    file_id: uuid.UUID,
    data: UpdateLifecycleState,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Transition a file through an allowed lifecycle state change."""
    file_record = await _get_file(db, file_id, for_update=True)
    await require_permission(db, user, "file", file_record.id, "editor", include_deleted=True)

    current_state = getattr(file_record, "lifecycle_state", "active")
    if data.state != current_state and await is_quarantine_managed(db, file_record):
        db.add(
            models.AuditEntry(
                user_id=user.id,
                action="governance.transition_denied",
                resource_type="file",
                resource_id=file_record.id,
                metadata_={"from": current_state, "to": data.state, "reason": "quarantine"},
            )
        )
        await db.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Quarantined files must be released through the security workflow",
        )
    if data.state in {"in_trash", "disposed"} and await has_active_legal_hold(db, file_record.id):
        db.add(
            models.AuditEntry(
                user_id=user.id,
                action="governance.transition_denied",
                resource_type="file",
                resource_id=file_record.id,
                metadata_={"from": current_state, "to": data.state, "reason": "legal_hold"},
            )
        )
        await db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "File is under active legal hold")
    if data.state != current_state and data.state not in ALLOWED_TRANSITIONS.get(current_state, set()):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Cannot transition from {current_state} to {data.state}",
        )

    file_record.lifecycle_state = data.state
    if data.state == "in_trash":
        file_record.is_deleted = True
    if data.state == "disposed":
        file_record.is_deleted = True
    if data.state == "active":
        file_record.is_deleted = False
        file_record.deleted_at = None

    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="lifecycle.transition",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={"from": current_state, "to": data.state},
        )
    )
    await db.commit()
    await db.refresh(file_record)
    return _lifecycle_response(file_record)


@router.patch("/files/{file_id}/retention", response_model=LifecycleResponse)
async def update_file_retention_policy(
    file_id: uuid.UUID,
    data: UpdateRetentionPolicy,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Set version retention policy fields for a file."""
    file_record = await _get_file(db, file_id, for_update=True)
    await require_permission(db, user, "file", file_record.id, "manager", include_deleted=True)

    if data.retention_category_id is not None:
        workspace_id = await file_workspace_id(db, file_record)
        category_result = await db.execute(
            select(models.RetentionCategory).where(
                models.RetentionCategory.id == data.retention_category_id,
                (
                    models.RetentionCategory.workspace_id.is_(None)
                    | (models.RetentionCategory.workspace_id == workspace_id)
                ),
            )
        )
        if not category_result.scalar_one_or_none():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Retention category not found")

    file_record.retention_category_id = data.retention_category_id
    file_record.version_retention_count = data.version_retention_count
    file_record.version_retention_days = data.version_retention_days
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="retention.update",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={
                "retention_category_id": str(data.retention_category_id) if data.retention_category_id else None,
                "version_retention_count": data.version_retention_count,
                "version_retention_days": data.version_retention_days,
            },
        )
    )
    await db.commit()
    await db.refresh(file_record)
    return _lifecycle_response(file_record)


@router.post("/files/{file_id}/prune-versions", response_model=PruneVersionsResponse)
async def prune_file_versions(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Prune old versions using the file's version retention count."""
    file_record = await _get_file(db, file_id, for_update=True)
    await require_permission(db, user, "file", file_record.id, "manager", include_deleted=True)

    if await has_active_legal_hold(db, file_record.id):
        db.add(
            models.AuditEntry(
                user_id=user.id,
                action="governance.version_prune_denied",
                resource_type="file",
                resource_id=file_record.id,
                metadata_={"reason": "legal_hold"},
            )
        )
        await db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "File is under active legal hold")

    retain_count = file_record.version_retention_count
    if retain_count is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No version retention count configured")

    result = await db.execute(
        select(models.FileVersion)
        .where(models.FileVersion.file_id == file_record.id)
        .order_by(models.FileVersion.version_number.desc())
    )
    versions = result.scalars().all()
    retained = list(versions[:retain_count])
    current = next((version for version in versions if version.id == file_record.current_version_id), None)
    if current and all(version.id != current.id for version in retained):
        retained = ([current] + retained)[:retain_count]

    retained_ids = {version.id for version in retained}
    to_prune = [version for version in versions if version.id not in retained_ids]
    for version in to_prune:
        await db.delete(version)

    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="versions.prune",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={
                "retained_count": len(retained_ids),
                "pruned_count": len(to_prune),
            },
        )
    )
    await db.commit()
    return PruneVersionsResponse(
        file_id=str(file_record.id),
        pruned_count=len(to_prune),
        retained_version_ids=[str(version.id) for version in sorted(retained, key=lambda item: item.version_number)],
    )
