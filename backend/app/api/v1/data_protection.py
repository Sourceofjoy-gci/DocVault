"""Data protection policy endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
import app.models as models
from app.services.permissions import require_permission

router = APIRouter(prefix="/data-protection", tags=["data-protection"])


class DataProtectionPolicyRequest(BaseModel):
    downloads_disabled: bool = False
    previews_disabled: bool = False
    reason: str | None = None


class DataProtectionPolicyResponse(BaseModel):
    id: str
    resource_type: str
    resource_id: str
    downloads_disabled: bool
    previews_disabled: bool
    reason: str | None
    created_by_id: str
    created_at: str
    updated_at: str


def _response(policy) -> DataProtectionPolicyResponse:
    return DataProtectionPolicyResponse(
        id=str(policy.id),
        resource_type=policy.resource_type,
        resource_id=str(policy.resource_id),
        downloads_disabled=policy.downloads_disabled,
        previews_disabled=policy.previews_disabled,
        reason=policy.reason,
        created_by_id=str(policy.created_by_id),
        created_at=policy.created_at.isoformat(),
        updated_at=policy.updated_at.isoformat(),
    )


async def _get_file_or_404(db: AsyncSession, file_id: uuid.UUID):
    result = await db.execute(
        select(models.FileRecord).where(
            models.FileRecord.id == file_id,
            models.FileRecord.is_deleted == False,  # noqa: E712
        )
    )
    file_record = result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return file_record


@router.get("/files/{file_id}/policy", response_model=DataProtectionPolicyResponse | None)
async def get_file_policy(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Return a file data-protection policy if one exists."""
    await _get_file_or_404(db, file_id)
    await require_permission(db, user, "file", file_id, "viewer")
    result = await db.execute(
        select(models.DataProtectionPolicy).where(
            and_(
                models.DataProtectionPolicy.resource_type == "file",
                models.DataProtectionPolicy.resource_id == file_id,
            )
        )
    )
    policy = result.scalar_one_or_none()
    return _response(policy) if policy else None


@router.put("/files/{file_id}/policy", response_model=DataProtectionPolicyResponse)
async def upsert_file_policy(
    file_id: uuid.UUID,
    data: DataProtectionPolicyRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Create or update a file-level data protection policy."""
    await _get_file_or_404(db, file_id)
    await require_permission(db, user, "file", file_id, "manager")
    result = await db.execute(
        select(models.DataProtectionPolicy).where(
            and_(
                models.DataProtectionPolicy.resource_type == "file",
                models.DataProtectionPolicy.resource_id == file_id,
            )
        )
    )
    policy = result.scalar_one_or_none()
    if policy is None:
        policy = models.DataProtectionPolicy(resource_type="file", resource_id=file_id, created_by_id=user.id)
        db.add(policy)
    policy.downloads_disabled = data.downloads_disabled
    policy.previews_disabled = data.previews_disabled
    policy.reason = data.reason
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="data_protection.update",
            resource_type="file",
            resource_id=file_id,
            metadata_={
                "downloads_disabled": data.downloads_disabled,
                "previews_disabled": data.previews_disabled,
                "reason": data.reason,
            },
        )
    )
    await db.commit()
    await db.refresh(policy)
    return _response(policy)
