"""Activity feed endpoints."""

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
import app.models as models
from app.services.permissions import require_permission

router = APIRouter(prefix="/activity", tags=["activity"])


class ActivityItemResponse(BaseModel):
    id: str
    type: str
    actor_id: str | None
    resource_type: str
    resource_id: str
    message: str
    created_at: str
    metadata: dict | None = None


@router.get("/files/{file_id}", response_model=list[ActivityItemResponse])
async def list_file_activity(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """List collaboration and audit activity for a file."""
    await require_permission(db, user, "file", file_id, "viewer")
    items: list[ActivityItemResponse] = []

    comments_result = await db.execute(
        select(models.Comment)
        .where(models.Comment.file_id == file_id)
        .order_by(models.Comment.created_at.desc())
    )
    for comment in comments_result.scalars().all():
        items.append(
            ActivityItemResponse(
                id=str(comment.id),
                type="comment",
                actor_id=str(comment.author_id),
                resource_type="file",
                resource_id=str(comment.file_id),
                message=comment.body,
                created_at=comment.created_at.isoformat(),
                metadata={"comment_id": str(comment.id)},
            )
        )

    audit_result = await db.execute(
        select(models.AuditEntry)
        .where(models.AuditEntry.resource_type == "file", models.AuditEntry.resource_id == file_id)
        .order_by(models.AuditEntry.created_at.desc())
    )
    for entry in audit_result.scalars().all():
        items.append(
            ActivityItemResponse(
                id=str(entry.id),
                type="audit",
                actor_id=str(entry.user_id) if entry.user_id else None,
                resource_type=entry.resource_type or "file",
                resource_id=str(entry.resource_id) if entry.resource_id else str(file_id),
                message=entry.action,
                created_at=entry.created_at.isoformat(),
                metadata=entry.metadata_,
            )
        )

    return sorted(items, key=lambda item: item.created_at, reverse=True)
