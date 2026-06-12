"""Audit log viewer and export endpoints."""

import csv
import io
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
import app.models as models

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditEntryResponse(BaseModel):
    id: str
    user_id: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    ip_address: str | None
    user_agent: str | None
    metadata: dict | None
    created_at: str


class AuditListResponse(BaseModel):
    items: list[AuditEntryResponse]
    total: int
    offset: int
    limit: int


def _entry_response(entry) -> AuditEntryResponse:
    return AuditEntryResponse(
        id=str(entry.id),
        user_id=str(entry.user_id) if entry.user_id else None,
        action=entry.action,
        resource_type=entry.resource_type,
        resource_id=str(entry.resource_id) if entry.resource_id else None,
        ip_address=entry.ip_address,
        user_agent=entry.user_agent,
        metadata=entry.metadata_,
        created_at=entry.created_at.isoformat(),
    )


def _audit_filters(
    user_id: uuid.UUID | None,
    action: str | None,
    resource_type: str | None,
    resource_id: uuid.UUID | None,
    date_from: datetime | None,
    date_to: datetime | None,
):
    filters = []
    if user_id is not None:
        filters.append(models.AuditEntry.user_id == user_id)
    if action:
        filters.append(models.AuditEntry.action == action)
    if resource_type:
        filters.append(models.AuditEntry.resource_type == resource_type)
    if resource_id is not None:
        filters.append(models.AuditEntry.resource_id == resource_id)
    if date_from is not None:
        filters.append(models.AuditEntry.created_at >= date_from)
    if date_to is not None:
        filters.append(models.AuditEntry.created_at <= date_to)
    return filters


@router.get("", response_model=AuditListResponse)
async def list_audit_entries(
    user_id: uuid.UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    """List audit entries with common administrator filters."""
    filters = _audit_filters(user_id, action, resource_type, resource_id, date_from, date_to)
    where_clause = and_(*filters) if filters else None

    count_query = select(func.count()).select_from(models.AuditEntry)
    query = select(models.AuditEntry).order_by(models.AuditEntry.created_at.desc()).offset(offset).limit(limit)
    if where_clause is not None:
        count_query = count_query.where(where_clause)
        query = query.where(where_clause)

    total = (await db.execute(count_query)).scalar_one()
    result = await db.execute(query)
    return AuditListResponse(
        items=[_entry_response(entry) for entry in result.scalars().all()],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/export.csv")
async def export_audit_csv(
    user_id: uuid.UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    """Export filtered audit entries as CSV."""
    filters = _audit_filters(user_id, action, resource_type, resource_id, date_from, date_to)
    query = select(models.AuditEntry).order_by(models.AuditEntry.created_at.desc())
    if filters:
        query = query.where(and_(*filters))
    result = await db.execute(query)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "user_id", "action", "resource_type", "resource_id", "ip_address", "user_agent", "created_at", "metadata"])
    for entry in result.scalars().all():
        writer.writerow(
            [
                str(entry.id),
                str(entry.user_id) if entry.user_id else "",
                entry.action,
                entry.resource_type or "",
                str(entry.resource_id) if entry.resource_id else "",
                entry.ip_address or "",
                entry.user_agent or "",
                entry.created_at.isoformat(),
                entry.metadata_ or {},
            ]
        )

    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit-export.csv"'},
    )
