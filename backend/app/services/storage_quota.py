"""Storage quota calculation and enforcement."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models


async def calculate_usage(db: AsyncSession, workspace_id: uuid.UUID | None = None) -> tuple[int, int]:
    query = select(func.coalesce(func.sum(models.FileRecord.size_bytes), 0), func.count(models.FileRecord.id)).where(
        models.FileRecord.is_deleted == False  # noqa: E712
    )
    if workspace_id:
        query = query.join(models.Folder, models.Folder.id == models.FileRecord.folder_id).where(
            models.Folder.workspace_id == workspace_id
        )
    result = await db.execute(query)
    total, count = result.one()
    return int(total or 0), int(count or 0)


async def get_applicable_quotas(db: AsyncSession, workspace_id: uuid.UUID | None = None):
    conditions = [and_(models.StorageQuota.scope_type == "global", models.StorageQuota.scope_id.is_(None))]
    if workspace_id:
        conditions.append(
            and_(models.StorageQuota.scope_type == "workspace", models.StorageQuota.scope_id == workspace_id)
        )
    result = await db.execute(select(models.StorageQuota).where(or_compat(*conditions)))
    return result.scalars().all()


def or_compat(*conditions):
    from sqlalchemy import or_

    return or_(*conditions)


async def ensure_storage_quota(db: AsyncSession, workspace_id: uuid.UUID, added_bytes: int) -> None:
    quotas = await get_applicable_quotas(db, workspace_id)
    if not quotas:
        return
    global_usage, _ = await calculate_usage(db, None)
    workspace_usage, _ = await calculate_usage(db, workspace_id)
    for quota in quotas:
        current_usage = workspace_usage if quota.scope_type == "workspace" else global_usage
        if current_usage + added_bytes > quota.limit_bytes:
            raise HTTPException(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                f"Storage quota exceeded for {quota.scope_type}",
            )
