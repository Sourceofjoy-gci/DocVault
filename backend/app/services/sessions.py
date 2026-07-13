"""Refresh-session invalidation shared by security-sensitive account changes."""

import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models


def utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def session_is_expired(session) -> bool:
    now = utcnow()
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        now = now.replace(tzinfo=None)
    return expires_at <= now


def refresh_session_for_update_query(session_id: uuid.UUID):
    return (
        select(models.RefreshSession)
        .where(models.RefreshSession.id == session_id)
        .with_for_update()
    )


async def revoke_user_sessions(db: AsyncSession, user_id: uuid.UUID) -> int:
    result = await db.execute(select(models.RefreshSession).where(models.RefreshSession.user_id == user_id))
    now = utcnow()
    revoked = 0
    for session in result.scalars().all():
        if session.revoked_at is None:
            session.revoked_at = now
            revoked += 1
    return revoked
