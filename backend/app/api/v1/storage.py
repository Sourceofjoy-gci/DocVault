"""Storage administration and quota endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, field_validator
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
import app.models as models
from app.services.storage_quota import calculate_usage

router = APIRouter(prefix="/storage", tags=["storage"])


class StorageQuotaCreate(BaseModel):
    scope_type: str
    scope_id: uuid.UUID | None = None
    limit_bytes: int

    @field_validator("scope_type")
    @classmethod
    def validate_scope_type(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"global", "workspace", "user"}:
            raise ValueError("scope_type must be global, workspace, or user")
        return normalized

    @field_validator("limit_bytes")
    @classmethod
    def validate_limit(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("limit_bytes must be positive")
        return value


class StorageQuotaUpdate(BaseModel):
    limit_bytes: int

    @field_validator("limit_bytes")
    @classmethod
    def validate_limit(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("limit_bytes must be positive")
        return value


class StorageQuotaResponse(BaseModel):
    id: str
    scope_type: str
    scope_id: str | None
    limit_bytes: int
    created_by_id: str
    created_at: str
    updated_at: str


class StorageSummary(BaseModel):
    total_storage_bytes: int
    file_count: int
    workspace_id: str | None = None
    quotas: list[StorageQuotaResponse]


def quota_response(quota) -> StorageQuotaResponse:
    return StorageQuotaResponse(
        id=str(quota.id),
        scope_type=quota.scope_type,
        scope_id=str(quota.scope_id) if quota.scope_id else None,
        limit_bytes=quota.limit_bytes,
        created_by_id=str(quota.created_by_id),
        created_at=quota.created_at.isoformat(),
        updated_at=quota.updated_at.isoformat(),
    )


def quota_scope_condition(scope_type: str, scope_id: uuid.UUID | None):
    if scope_id is None:
        return and_(models.StorageQuota.scope_type == scope_type, models.StorageQuota.scope_id.is_(None))
    return and_(models.StorageQuota.scope_type == scope_type, models.StorageQuota.scope_id == scope_id)


@router.get("/summary", response_model=StorageSummary)
async def storage_summary(
    workspace_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    total, count = await calculate_usage(db, workspace_id)
    quota_query = select(models.StorageQuota)
    if workspace_id:
        quota_query = quota_query.where(
            (models.StorageQuota.scope_id == workspace_id)
            | ((models.StorageQuota.scope_type == "global") & (models.StorageQuota.scope_id.is_(None)))
        )
    result = await db.execute(quota_query.order_by(models.StorageQuota.scope_type, models.StorageQuota.created_at))
    return StorageSummary(
        total_storage_bytes=total,
        file_count=count,
        workspace_id=str(workspace_id) if workspace_id else None,
        quotas=[quota_response(quota) for quota in result.scalars().all()],
    )


@router.get("/quotas", response_model=list[StorageQuotaResponse])
async def list_quotas(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    result = await db.execute(select(models.StorageQuota).order_by(models.StorageQuota.scope_type, models.StorageQuota.created_at))
    return [quota_response(quota) for quota in result.scalars().all()]


@router.post("/quotas", response_model=StorageQuotaResponse, status_code=status.HTTP_201_CREATED)
async def create_quota(
    data: StorageQuotaCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    if data.scope_type == "global":
        data.scope_id = None
    elif data.scope_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "scope_id is required for scoped quotas")
    existing = await db.execute(select(models.StorageQuota).where(quota_scope_condition(data.scope_type, data.scope_id)))
    if existing.scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "Storage quota already exists for scope")
    quota = models.StorageQuota(
        scope_type=data.scope_type,
        scope_id=data.scope_id,
        limit_bytes=data.limit_bytes,
        created_by_id=user.id,
    )
    db.add(quota)
    await db.commit()
    await db.refresh(quota)
    return quota_response(quota)


@router.patch("/quotas/{quota_id}", response_model=StorageQuotaResponse)
async def update_quota(
    quota_id: uuid.UUID,
    data: StorageQuotaUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    result = await db.execute(select(models.StorageQuota).where(models.StorageQuota.id == quota_id))
    quota = result.scalar_one_or_none()
    if not quota:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Storage quota not found")
    quota.limit_bytes = data.limit_bytes
    await db.commit()
    await db.refresh(quota)
    return quota_response(quota)


@router.delete("/quotas/{quota_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quota(
    quota_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    result = await db.execute(select(models.StorageQuota).where(models.StorageQuota.id == quota_id))
    quota = result.scalar_one_or_none()
    if not quota:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Storage quota not found")
    await db.delete(quota)
    await db.commit()
    return None
