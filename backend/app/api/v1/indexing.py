"""Indexing and OCR job endpoints."""

import uuid
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.config import settings
from app.models import FileRecord, FileVersion, IndexingJob, User
from app.services.permissions import can_access, require_permission
from app.tasks.files import task_ocr_file

router = APIRouter(prefix="/indexing", tags=["indexing"])
logger = logging.getLogger(__name__)


class IndexingJobResponse(BaseModel):
    id: str
    file_id: str
    file_version_id: str
    job_type: str
    status: str
    error_message: str | None
    extracted_text: str | None
    created_by_id: str
    created_at: str
    updated_at: str
    completed_at: str | None


class UpdateIndexingJob(BaseModel):
    status: str
    error_message: str | None = None
    extracted_text: str | None = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        allowed = {"queued", "running", "completed", "failed"}
        if value not in allowed:
            raise ValueError(f"status must be one of {allowed}")
        return value


def job_response(job: IndexingJob) -> IndexingJobResponse:
    return IndexingJobResponse(
        id=str(job.id),
        file_id=str(job.file_id),
        file_version_id=str(job.file_version_id),
        job_type=job.job_type,
        status=job.status,
        error_message=job.error_message,
        extracted_text=job.extracted_text,
        created_by_id=str(job.created_by_id),
        created_at=job.created_at.isoformat(),
        updated_at=job.updated_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
    )


@router.post("/files/{file_id}/ocr", response_model=IndexingJobResponse, status_code=status.HTTP_201_CREATED)
async def create_ocr_job(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    file_result = await db.execute(select(FileRecord).where(FileRecord.id == file_id, FileRecord.is_deleted == False))  # noqa: E712
    file_record = file_result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    await require_permission(db, user, "file", file_id, "viewer")
    if not file_record.current_version_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No current version")
    version_result = await db.execute(
        select(FileVersion).where(FileVersion.id == file_record.current_version_id)
    )
    version = version_result.scalar_one_or_none()
    if not version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No current version")
    if settings.MALWARE_SCAN_REQUIRED and version.virus_scan_status != "clean":
        raise HTTPException(423, "File has not passed malware scanning")

    active_result = await db.execute(
        select(IndexingJob).where(
            IndexingJob.file_version_id == file_record.current_version_id,
            IndexingJob.job_type == "ocr",
            IndexingJob.status.in_(("queued", "running")),
        )
    )
    if active_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "OCR is already queued for this version")

    job = IndexingJob(
        file_id=file_record.id,
        file_version_id=file_record.current_version_id,
        job_type="ocr",
        status="queued",
        created_by_id=user.id,
    )
    db.add(job)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "OCR is already queued for this version") from exc
    await db.refresh(job)
    try:
        task_ocr_file.delay(str(job.id))
    except Exception:
        logger.exception("Failed to queue OCR job_id=%s; scheduled reconciliation will retry", job.id)
    return job_response(job)


@router.get("/jobs", response_model=list[IndexingJobResponse])
async def list_indexing_jobs(
    file_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    query = select(IndexingJob).order_by(IndexingJob.created_at.desc())
    if file_id:
        query = query.where(IndexingJob.file_id == file_id)
    result = await db.execute(query)
    jobs = []
    for job in result.scalars().all():
        if await can_access(db, user, "file", job.file_id, "viewer"):
            jobs.append(job_response(job))
    return jobs


@router.patch("/jobs/{job_id}", response_model=IndexingJobResponse)
async def update_indexing_job(
    job_id: uuid.UUID,
    data: UpdateIndexingJob,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    raise HTTPException(
        status.HTTP_405_METHOD_NOT_ALLOWED,
        "Indexing job state is worker-managed",
        headers={"Allow": "GET"},
    )
