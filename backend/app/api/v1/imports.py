"""Bulk import job endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_records_administrator
import app.models as models
from app.tasks.imports import run_import_job

router = APIRouter(prefix="/imports", tags=["imports"])


class ImportJobCreate(BaseModel):
    workspace_id: uuid.UUID
    source_uri: str


class ImportExportJobResponse(BaseModel):
    id: str
    job_type: str
    status: str
    workspace_id: str
    created_by_id: str
    parameters: dict
    result: dict | None
    created_at: str
    updated_at: str
    completed_at: str | None


def job_response(job) -> ImportExportJobResponse:
    return ImportExportJobResponse(
        id=str(job.id),
        job_type=job.job_type,
        status=job.status,
        workspace_id=str(job.workspace_id),
        created_by_id=str(job.created_by_id),
        parameters=job.parameters,
        result=job.result,
        created_at=job.created_at.isoformat(),
        updated_at=job.updated_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
    )


async def ensure_workspace(db: AsyncSession, workspace_id: uuid.UUID):
    result = await db.execute(select(models.Workspace).where(models.Workspace.id == workspace_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")


@router.post("/jobs", response_model=ImportExportJobResponse, status_code=status.HTTP_201_CREATED)
async def create_import_job(
    data: ImportJobCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    await ensure_workspace(db, data.workspace_id)
    job = models.ImportExportJob(
        job_type="import",
        status="queued",
        workspace_id=data.workspace_id,
        created_by_id=user.id,
        parameters={"source_uri": data.source_uri},
        result={"message": "Import queued", "imported_count": 0, "failed_count": 0},
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    try:
        run_import_job.delay(str(job.id))
    except Exception:
        pass
    return job_response(job)


@router.get("/jobs/{job_id}", response_model=ImportExportJobResponse)
async def get_import_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    result = await db.execute(select(models.ImportExportJob).where(models.ImportExportJob.id == job_id, models.ImportExportJob.job_type == "import"))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Import job not found")
    return job_response(job)
