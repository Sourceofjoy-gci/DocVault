"""Audit log viewer and export endpoints."""

import csv
import io
import uuid
from collections import defaultdict
from collections.abc import Callable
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
    user_display_name: str | None = None
    user_email: str | None = None
    user_label: str | None = None
    action: str
    resource_type: str | None
    resource_id: str | None
    resource_label: str | None = None
    ip_address: str | None
    user_agent: str | None
    metadata: dict | None
    created_at: str


class AuditListResponse(BaseModel):
    items: list[AuditEntryResponse]
    total: int
    offset: int
    limit: int


def _user_label(user) -> str | None:
    if not user:
        return None
    display_name = (getattr(user, "display_name", "") or "").strip()
    email = (getattr(user, "email", "") or "").strip()
    if display_name and email and display_name != email:
        return f"{display_name} ({email})"
    return display_name or email or None


def _estate_file_label(estate_file) -> str:
    estate_no = (getattr(estate_file, "estate_file_no", "") or "").strip()
    deceased = (getattr(estate_file, "deceased_full_name", "") or "").strip()
    if estate_no and deceased:
        return f"{estate_no} - {deceased}"
    return estate_no or deceased or "Estate file"


def _resource_labelers() -> dict[str, tuple[type, Callable[[object], str]]]:
    return {
        "user": (models.User, lambda item: _user_label(item) or "User"),
        "file": (models.FileRecord, lambda item: getattr(item, "name", None) or "File"),
        "folder": (models.Folder, lambda item: getattr(item, "name", None) or "Folder"),
        "workspace": (models.Workspace, lambda item: getattr(item, "name", None) or "Workspace"),
        "estate_file": (models.EstateFile, _estate_file_label),
        "group": (models.Group, lambda item: getattr(item, "name", None) or "Group"),
    }


async def _audit_context(db: AsyncSession, entries: list[models.AuditEntry]):
    user_ids = {entry.user_id for entry in entries if entry.user_id}
    users_by_id = {}
    if user_ids:
        result = await db.execute(select(models.User).where(models.User.id.in_(user_ids)))
        users_by_id = {user.id: user for user in result.scalars().all()}

    resource_ids_by_type: dict[str, set[uuid.UUID]] = defaultdict(set)
    for entry in entries:
        if entry.resource_type and entry.resource_id:
            resource_ids_by_type[entry.resource_type].add(entry.resource_id)

    resource_labels: dict[tuple[str, uuid.UUID], str] = {}
    labelers = _resource_labelers()
    for resource_type, resource_ids in resource_ids_by_type.items():
        labeler = labelers.get(resource_type)
        if not labeler:
            continue
        model, build_label = labeler
        result = await db.execute(select(model).where(model.id.in_(resource_ids)))
        for resource in result.scalars().all():
            resource_labels[(resource_type, resource.id)] = build_label(resource)

    return users_by_id, resource_labels


def _entry_response(entry, users_by_id: dict | None = None, resource_labels: dict | None = None) -> AuditEntryResponse:
    actor = users_by_id.get(entry.user_id) if users_by_id and entry.user_id else None
    resource_label = None
    if resource_labels and entry.resource_type and entry.resource_id:
        resource_label = resource_labels.get((entry.resource_type, entry.resource_id))
    return AuditEntryResponse(
        id=str(entry.id),
        user_id=str(entry.user_id) if entry.user_id else None,
        user_display_name=getattr(actor, "display_name", None) if actor else None,
        user_email=getattr(actor, "email", None) if actor else None,
        user_label=_user_label(actor),
        action=entry.action,
        resource_type=entry.resource_type,
        resource_id=str(entry.resource_id) if entry.resource_id else None,
        resource_label=resource_label,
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
    entries = list(result.scalars().all())
    users_by_id, resource_labels = await _audit_context(db, entries)
    return AuditListResponse(
        items=[_entry_response(entry, users_by_id, resource_labels) for entry in entries],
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
    entries = list(result.scalars().all())
    users_by_id, resource_labels = await _audit_context(db, entries)

    from app.services.csv_security import safe_csv_cell

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "id",
        "user_id",
        "user_display_name",
        "user_email",
        "user_label",
        "action",
        "resource_type",
        "resource_id",
        "resource_label",
        "ip_address",
        "user_agent",
        "created_at",
        "metadata",
    ])
    for entry in entries:
        response = _entry_response(entry, users_by_id, resource_labels)
        writer.writerow(
            [safe_csv_cell(value) for value in [
                response.id,
                response.user_id or "",
                response.user_display_name or "",
                response.user_email or "",
                response.user_label or "",
                response.action,
                response.resource_type or "",
                response.resource_id or "",
                response.resource_label or "",
                response.ip_address or "",
                response.user_agent or "",
                response.created_at,
                response.metadata or {},
            ]]
        )

    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit-export.csv"'},
    )
