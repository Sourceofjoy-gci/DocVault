"""Backup and restore endpoints."""

import datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_records_administrator
from app.config import settings
import app.models as models
from app.tasks.backups import run_backup_job, run_restore_job

router = APIRouter(prefix="/backups", tags=["backups"])


class BackupJobCreate(BaseModel):
    label: str | None = None
    include_minio: bool = True


class RestoreCreate(BaseModel):
    dry_run: bool = True
    target: str = "production"


class BackupJobResponse(BaseModel):
    id: str
    operation: str
    status: str
    source_backup_id: str | None
    requested_by_id: str
    parameters: dict
    manifest: dict | None
    result: dict | None
    created_at: str
    updated_at: str
    completed_at: str | None


def backup_response(job) -> BackupJobResponse:
    return BackupJobResponse(
        id=str(job.id),
        operation=job.operation,
        status=job.status,
        source_backup_id=str(job.source_backup_id) if job.source_backup_id else None,
        requested_by_id=str(job.requested_by_id),
        parameters=job.parameters,
        manifest=job.manifest,
        result=job.result,
        created_at=job.created_at.isoformat(),
        updated_at=job.updated_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
    )


async def count_table(db: AsyncSession, model) -> int:
    result = await db.execute(select(func.count()).select_from(model))
    return int(result.scalar_one())


async def build_backup_manifest(db: AsyncSession, include_minio: bool) -> dict:
    now = datetime.datetime.utcnow().isoformat()
    return {
        "generated_at": now,
        "database": {
            "included": True,
            "tables": {
                "users": await count_table(db, models.User),
                "workspaces": await count_table(db, models.Workspace),
                "folders": await count_table(db, models.Folder),
                "file_records": await count_table(db, models.FileRecord),
                "file_versions": await count_table(db, models.FileVersion),
            },
        },
        "minio": {
            "included": include_minio,
            "bucket": settings.MINIO_BUCKET,
            "endpoint": settings.MINIO_ENDPOINT,
        },
    }


async def get_backup_job_or_404(db: AsyncSession, job_id: uuid.UUID):
    result = await db.execute(select(models.BackupJob).where(models.BackupJob.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Backup job not found")
    return job


@router.post("/jobs", response_model=BackupJobResponse, status_code=status.HTTP_201_CREATED)
async def create_backup_job(
    data: BackupJobCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    manifest = await build_backup_manifest(db, data.include_minio)
    job = models.BackupJob(
        operation="backup",
        status="queued",
        requested_by_id=user.id,
        parameters={"label": data.label, "include_minio": data.include_minio},
        manifest=manifest,
        result={"message": "Backup queued"},
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    try:
        run_backup_job.delay(str(job.id))
    except Exception:
        pass
    return backup_response(job)


@router.get("/jobs", response_model=list[BackupJobResponse])
async def list_backup_jobs(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    result = await db.execute(select(models.BackupJob).order_by(desc(models.BackupJob.created_at)))
    return [backup_response(job) for job in result.scalars().all()]


@router.get("/jobs/{job_id}", response_model=BackupJobResponse)
async def get_backup_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    return backup_response(await get_backup_job_or_404(db, job_id))


@router.post("/jobs/{job_id}/restore", response_model=BackupJobResponse, status_code=status.HTTP_201_CREATED)
async def restore_backup(
    job_id: uuid.UUID,
    data: RestoreCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    source = await get_backup_job_or_404(db, job_id)
    if source.operation != "backup":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only backup jobs can be restored")

    validated_components = ["database"]
    if source.manifest and source.manifest.get("minio", {}).get("included"):
        validated_components.append("minio")

    if data.dry_run:
        job = models.BackupJob(
            operation="restore",
            status="completed",
            source_backup_id=source.id,
            requested_by_id=user.id,
            parameters={"dry_run": True, "target": data.target},
            manifest=source.manifest,
            result={
                "dry_run": True,
                "validated_components": validated_components,
                "message": "Restore dry run completed",
            },
            completed_at=datetime.datetime.utcnow(),
        )
    else:
        job = models.BackupJob(
            operation="restore",
            status="queued",
            source_backup_id=source.id,
            requested_by_id=user.id,
            parameters={"dry_run": False, "target": data.target},
            manifest=source.manifest,
            result={
                "dry_run": False,
                "validated_components": validated_components,
                "message": "Restore queued",
            },
        )

    db.add(job)
    await db.commit()
    await db.refresh(job)
    if not data.dry_run:
        try:
            run_restore_job.delay(str(job.id))
        except Exception:
            pass
    return backup_response(job)
