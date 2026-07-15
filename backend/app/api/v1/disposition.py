"""Disposition queue and certificate endpoints."""

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_records_administrator
import app.models as models
from app.services.governance import has_active_legal_hold

router = APIRouter(prefix="/disposition", tags=["disposition"])


class DispositionActionRequest(BaseModel):
    reason: str | None = None


class CompleteDispositionRequest(BaseModel):
    action: str
    reason: str | None = None


class DispositionResponse(BaseModel):
    id: str
    file_id: str
    retention_category_id: str
    status: str
    action: str
    reason: str | None
    requested_by_id: str | None
    approved_by_id: str | None
    rejected_by_id: str | None
    completed_by_id: str | None
    certificate: dict | None
    created_at: str
    updated_at: str
    approved_at: str | None
    rejected_at: str | None
    completed_at: str | None


def _response(record) -> DispositionResponse:
    return DispositionResponse(
        id=str(record.id),
        file_id=str(record.file_id),
        retention_category_id=str(record.retention_category_id),
        status=record.status,
        action=record.action,
        reason=record.reason,
        requested_by_id=str(record.requested_by_id) if record.requested_by_id else None,
        approved_by_id=str(record.approved_by_id) if record.approved_by_id else None,
        rejected_by_id=str(record.rejected_by_id) if record.rejected_by_id else None,
        completed_by_id=str(record.completed_by_id) if record.completed_by_id else None,
        certificate=record.certificate,
        created_at=record.created_at.isoformat(),
        updated_at=record.updated_at.isoformat(),
        approved_at=record.approved_at.isoformat() if record.approved_at else None,
        rejected_at=record.rejected_at.isoformat() if record.rejected_at else None,
        completed_at=record.completed_at.isoformat() if record.completed_at else None,
    )


async def _get_record(db: AsyncSession, disposition_id: uuid.UUID, *, for_update: bool = False):
    query = select(models.DispositionRecord).where(models.DispositionRecord.id == disposition_id)
    if for_update:
        query = query.with_for_update()
    result = await db.execute(query)
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Disposition record not found")
    return record


async def _has_active_legal_hold(db: AsyncSession, file_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(models.LegalHold).where(
            and_(models.LegalHold.file_id == file_id, models.LegalHold.released_at.is_(None))
        )
    )
    return result.scalar_one_or_none() is not None


@router.post("/generate", response_model=list[DispositionResponse], status_code=status.HTTP_201_CREATED)
async def generate_disposition_queue(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    """Generate disposition queue records for files due under retention categories."""
    existing_result = await db.execute(select(models.DispositionRecord.file_id))
    existing_file_ids = set(existing_result.scalars().all())
    result = await db.execute(
        select(models.FileRecord, models.RetentionCategory).join(
            models.RetentionCategory,
            models.RetentionCategory.id == models.FileRecord.retention_category_id,
        )
    )
    now = datetime.utcnow()
    generated = []
    for file_record, category in result.all():
        if file_record.is_deleted or file_record.id in existing_file_ids:
            continue
        if await _has_active_legal_hold(db, file_record.id):
            continue
        due_at = file_record.created_at + timedelta(days=category.retention_days)
        if due_at > now:
            continue
        record = models.DispositionRecord(
            file_id=file_record.id,
            retention_category_id=category.id,
            action=category.disposal_action,
            requested_by_id=user.id,
            status="queued",
        )
        db.add(record)
        await db.flush()
        generated.append(record)
    await db.commit()
    for record in generated:
        await db.refresh(record)
    return [_response(record) for record in generated]


@router.get("/queue", response_model=list[DispositionResponse])
async def list_disposition_queue(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    result = await db.execute(
        select(models.DispositionRecord)
        .where(models.DispositionRecord.status.in_(("queued", "approved")))
        .order_by(models.DispositionRecord.created_at.asc())
    )
    return [_response(record) for record in result.scalars().all()]


@router.post("/{disposition_id}/approve", response_model=DispositionResponse)
async def approve_disposition(
    disposition_id: uuid.UUID,
    data: DispositionActionRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    record = await _get_record(db, disposition_id, for_update=True)
    if record.status != "queued":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only queued dispositions can be approved")
    record.status = "approved"
    record.reason = data.reason
    record.approved_by_id = user.id
    record.approved_at = datetime.utcnow()
    db.add(models.AuditEntry(user_id=user.id, action="disposition.approve", resource_type="file", resource_id=record.file_id, metadata_={"disposition_id": str(record.id)}))
    await db.commit()
    await db.refresh(record)
    return _response(record)


@router.post("/{disposition_id}/reject", response_model=DispositionResponse)
async def reject_disposition(
    disposition_id: uuid.UUID,
    data: DispositionActionRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    record = await _get_record(db, disposition_id, for_update=True)
    if record.status != "queued":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only queued dispositions can be rejected")
    record.status = "rejected"
    record.reason = data.reason
    record.rejected_by_id = user.id
    record.rejected_at = datetime.utcnow()
    db.add(models.AuditEntry(user_id=user.id, action="disposition.reject", resource_type="file", resource_id=record.file_id, metadata_={"disposition_id": str(record.id)}))
    await db.commit()
    await db.refresh(record)
    return _response(record)


@router.post("/{disposition_id}/complete", response_model=DispositionResponse)
async def complete_disposition(
    disposition_id: uuid.UUID,
    data: CompleteDispositionRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    record = await _get_record(db, disposition_id, for_update=True)
    if record.status != "approved":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only approved dispositions can be completed")
    file_result = await db.execute(
        select(models.FileRecord)
        .where(models.FileRecord.id == record.file_id)
        .with_for_update()
    )
    file_record = file_result.scalar_one_or_none()
    category_result = await db.execute(select(models.RetentionCategory).where(models.RetentionCategory.id == record.retention_category_id))
    category = category_result.scalar_one_or_none()
    if not file_record or not category:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Disposition source record not found")

    if data.action in {"delete", "destroy", "dispose"} and await has_active_legal_hold(db, file_record.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "File is protected by an active legal hold")

    if data.action == "archive":
        file_record.lifecycle_state = "archived"
    elif data.action in {"delete", "destroy", "dispose"}:
        file_record.lifecycle_state = "disposed"
        file_record.is_deleted = True
        file_record.deleted_at = datetime.utcnow()

    record.status = "completed"
    record.action = data.action
    record.reason = data.reason or record.reason
    record.completed_by_id = user.id
    record.completed_at = datetime.utcnow()
    record.certificate = {
        "file_id": str(file_record.id),
        "file_name": file_record.name,
        "file_hash": file_record.hash_sha256,
        "approved_by_id": str(record.approved_by_id) if record.approved_by_id else None,
        "completed_by_id": str(user.id),
        "completed_at": record.completed_at.isoformat(),
        "action_taken": data.action,
        "reason": record.reason,
        "retention_category_id": str(category.id),
        "retention_rule": category.name,
    }
    db.add(models.AuditEntry(user_id=user.id, action="disposition.complete", resource_type="file", resource_id=record.file_id, metadata_=record.certificate))
    await db.commit()
    await db.refresh(record)
    return _response(record)


@router.get("/{disposition_id}/certificate")
async def get_disposition_certificate(
    disposition_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    record = await _get_record(db, disposition_id)
    if not record.certificate:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Disposition certificate not found")
    return record.certificate
