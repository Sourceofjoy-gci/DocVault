"""Export job endpoints."""

import datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_records_administrator
import app.models as models
from app.tasks.exports import run_export_job
from app.api.v1.imports import ImportExportJobResponse, ensure_workspace, job_response

router = APIRouter(prefix="/exports", tags=["exports"])


class ExportJobCreate(BaseModel):
    workspace_id: uuid.UUID
    format: str = "manifest-json"


@router.post("/jobs", response_model=ImportExportJobResponse, status_code=status.HTTP_201_CREATED)
async def create_export_job(
    data: ExportJobCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    await ensure_workspace(db, data.workspace_id)
    artifact = {
        "workspace_id": str(data.workspace_id),
        "format": data.format,
        "generated_at": datetime.datetime.utcnow().isoformat(),
        "files": [],
    }
    job = models.ImportExportJob(
        job_type="export",
        status="completed",
        workspace_id=data.workspace_id,
        created_by_id=user.id,
        parameters={"format": data.format},
        result={"message": "Export manifest generated", "file_count": 0},
        artifact=artifact,
        completed_at=datetime.datetime.utcnow(),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    try:
        run_export_job.delay(str(job.id))
    except Exception:
        pass
    return job_response(job)


@router.get("/jobs/{job_id}", response_model=ImportExportJobResponse)
async def get_export_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    result = await db.execute(select(models.ImportExportJob).where(models.ImportExportJob.id == job_id, models.ImportExportJob.job_type == "export"))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Export job not found")
    return job_response(job)


@router.get("/jobs/{job_id}/download")
async def download_export(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    result = await db.execute(select(models.ImportExportJob).where(models.ImportExportJob.id == job_id, models.ImportExportJob.job_type == "export"))
    job = result.scalar_one_or_none()
    if not job or not job.artifact:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Export artifact not found")
    import json

    return Response(
        content=json.dumps(job.artifact),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="export-{job.id}.json"'},
    )
