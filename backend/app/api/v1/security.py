"""Security and quarantine administration endpoints."""

import datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import and_, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
import app.models as models

router = APIRouter(prefix="/security", tags=["security"])


class QuarantineRequest(BaseModel):
    reason: str | None = None


class QuarantineItemResponse(BaseModel):
    version_id: str
    file_id: str
    file_name: str
    scan_status: str
    scan_at: str | None
    reason: str | None = None


def _response(version, file_record, reason: str | None = None) -> QuarantineItemResponse:
    return QuarantineItemResponse(
        version_id=str(version.id),
        file_id=str(file_record.id),
        file_name=file_record.name,
        scan_status=version.virus_scan_status or "unknown",
        scan_at=version.virus_scan_at.isoformat() if version.virus_scan_at else None,
        reason=reason,
    )


async def _get_version_and_file(db: AsyncSession, version_id: uuid.UUID):
    result = await db.execute(
        select(models.FileVersion, models.FileRecord)
        .join(models.FileRecord, models.FileRecord.id == models.FileVersion.file_id)
        .where(models.FileVersion.id == version_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File version not found")
    return row


@router.get("/quarantine", response_model=list[QuarantineItemResponse])
async def list_quarantine(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    """List quarantined file versions for administrators."""
    result = await db.execute(
        select(models.FileVersion, models.FileRecord)
        .join(models.FileRecord, models.FileRecord.id == models.FileVersion.file_id)
        .where(models.FileVersion.virus_scan_status.in_(("quarantined", "infected")))
        .order_by(models.FileVersion.virus_scan_at.desc().nullslast())
    )
    return [_response(version, file_record) for version, file_record in result.all()]


@router.post("/versions/{version_id}/quarantine", response_model=QuarantineItemResponse)
async def quarantine_version(
    version_id: uuid.UUID,
    data: QuarantineRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    """Mark a file version as quarantined."""
    version, file_record = await _get_version_and_file(db, version_id)
    version.virus_scan_status = "quarantined"
    version.virus_scan_at = datetime.datetime.utcnow()
    file_record.lifecycle_state = "quarantined"
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="security.quarantine",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={"version_id": str(version.id), "reason": data.reason},
        )
    )
    await db.commit()
    await db.refresh(version)
    await db.refresh(file_record)
    return _response(version, file_record, data.reason)


@router.post("/versions/{version_id}/release", response_model=QuarantineItemResponse)
async def release_version(
    version_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    """Release a quarantined file version after administrator review."""
    version, file_record = await _get_version_and_file(db, version_id)
    version.virus_scan_status = "clean"
    version.virus_scan_at = datetime.datetime.utcnow()
    if file_record.lifecycle_state == "quarantined":
        file_record.lifecycle_state = "active"
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="security.release",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={"version_id": str(version.id)},
        )
    )
    await db.commit()
    await db.refresh(version)
    await db.refresh(file_record)
    return _response(version, file_record)


@router.delete("/versions/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quarantined_version(
    version_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    """Permanently delete a quarantined file and its versions."""
    version, file_record = await _get_version_and_file(db, version_id)
    if version.virus_scan_status not in {"quarantined", "infected"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only quarantined files can be deleted here")

    file_record.current_version_id = None
    await db.flush()
    await db.execute(delete(models.FileStar).where(models.FileStar.file_id == file_record.id))
    await db.execute(delete(models.MetadataValue).where(models.MetadataValue.file_id == file_record.id))
    if hasattr(models, "Comment"):
        await db.execute(delete(models.Comment).where(models.Comment.file_id == file_record.id))
    await db.execute(delete(models.FileVersion).where(models.FileVersion.file_id == file_record.id))
    await db.delete(file_record)
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="security.delete_quarantine",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={"version_id": str(version.id)},
        )
    )
    await db.commit()
    return None
