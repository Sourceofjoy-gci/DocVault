"""Audit logging Celery task."""

import asyncio
import uuid

from app.worker import celery_app
from app.db.session import async_session_maker
from app.models import AuditEntry


@celery_app.task(name="audit.log")
def log_audit(
    user_id: str,
    action: str,
    resource_type: str,
    resource_id: str = None,
    ip_address: str = None,
    metadata: dict = None,
):
    """Log an audit entry asynchronously."""
    asyncio.run(_insert(user_id, action, resource_type, resource_id, ip_address, metadata))


async def _insert(
    user_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    ip_address: str,
    metadata: dict,
):
    async with async_session_maker() as db:
        entry = AuditEntry(
            user_id=uuid.UUID(user_id) if user_id else None,
            action=action,
            resource_type=resource_type,
            resource_id=uuid.UUID(resource_id) if resource_id else None,
            ip_address=ip_address,
            metadata_=metadata or {},
        )
        db.add(entry)
        await db.commit()
