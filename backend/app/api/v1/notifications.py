"""Notification endpoints."""

import datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
import app.models as models

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationResponse(BaseModel):
    id: str
    user_id: str
    actor_id: str | None
    type: str
    resource_type: str
    resource_id: str
    message: str
    is_read: bool
    created_at: str
    read_at: str | None


def _notification_response(notification) -> NotificationResponse:
    return NotificationResponse(
        id=str(notification.id),
        user_id=str(notification.user_id),
        actor_id=str(notification.actor_id) if notification.actor_id else None,
        type=notification.type,
        resource_type=notification.resource_type,
        resource_id=str(notification.resource_id),
        message=notification.message,
        is_read=notification.is_read,
        created_at=notification.created_at.isoformat(),
        read_at=notification.read_at.isoformat() if notification.read_at else None,
    )


@router.get("", response_model=list[NotificationResponse])
async def list_notifications(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """List notifications for the current user."""
    result = await db.execute(
        select(models.Notification)
        .where(models.Notification.user_id == user.id)
        .order_by(models.Notification.created_at.desc())
    )
    return [_notification_response(notification) for notification in result.scalars().all()]


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Mark one notification as read."""
    result = await db.execute(
        select(models.Notification).where(
            models.Notification.id == notification_id,
            models.Notification.user_id == user.id,
        )
    )
    notification = result.scalar_one_or_none()
    if not notification:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")

    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.datetime.utcnow()
        await db.commit()
        await db.refresh(notification)
    return _notification_response(notification)
