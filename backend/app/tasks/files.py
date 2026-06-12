"""File processing Celery tasks."""

import asyncio
import logging
import time
import uuid
from datetime import datetime

from sqlalchemy import select

from app.worker import celery_app
from app.db.session import async_session_maker
from app.models import FileVersion, IndexingJob
from app.core.storage import get_bucket, get_minio_client

logger = logging.getLogger(__name__)


@celery_app.task(name="files.virus_scan")
def task_virus_scan(file_version_id: str) -> dict:
    """
    Placeholder virus scan task.
    In Phase 8 (ClamAV integration), this will run `clamscan` on the MinIO object
    and record the result (clean/quarantined) in the FileVersion record.
    """
    logger.info("Virus scan requested for file_version_id=%s", file_version_id)
    # Simulate scan work
    time.sleep(1)
    result = "clean"
    logger.info("Virus scan complete for file_version_id=%s result=%s", file_version_id, result)

    # Update FileVersion scan status via async DB call
    asyncio.run(_update_scan_result(file_version_id, result))
    return {"file_version_id": file_version_id, "scan_result": result}


async def _update_scan_result(file_version_id: str, result: str):
    async with async_session_maker() as db:
        from sqlalchemy import select
        res = await db.execute(select(FileVersion).where(FileVersion.id == uuid.UUID(file_version_id)))
        version = res.scalar_one_or_none()
        if version:
            version.virus_scan_status = result
            version.virus_scan_at = datetime.utcnow()
            await db.commit()


@celery_app.task(name="files.generate_thumbnail")
def task_generate_thumbnail(file_version_id: str) -> dict:
    """
    Placeholder thumbnail generation task.
    In Phase 10 (Thumbnails), this will generate a thumbnail from PDF/image
    using Pillow and store it in MinIO under `thumbnails/` prefix.
    """
    logger.info("Thumbnail generation requested for file_version_id=%s", file_version_id)
    # Simulate thumbnail work
    time.sleep(2)
    thumbnail_key = f"thumbnails/{file_version_id}.jpg"
    logger.info("Thumbnail generated for file_version_id=%s key=%s", file_version_id, thumbnail_key)
    return {"file_version_id": file_version_id, "thumbnail_key": thumbnail_key}


@celery_app.task(name="files.index_file")
def task_index_file(file_version_id: str) -> dict:
    """Index a file version into OpenSearch."""
    logger.info("File indexing requested for file_version_id=%s", file_version_id)
    return asyncio.run(_index_file_version(file_version_id))


async def _index_file_version(file_version_id: str) -> dict:
    from app.services.search_index import index_file_version

    async with async_session_maker() as db:
        document = await index_file_version(db, uuid.UUID(file_version_id))
    logger.info("File indexing complete for file_version_id=%s", file_version_id)
    return {"file_version_id": file_version_id, "file_id": document["file_id"], "indexed": True}


@celery_app.task(name="files.ocr_file")
def task_ocr_file(indexing_job_id: str) -> dict:
    """Run OCR extraction for an indexing job."""
    logger.info("OCR requested for indexing_job_id=%s", indexing_job_id)
    return asyncio.run(_run_ocr_job(indexing_job_id))


async def _run_ocr_job(indexing_job_id: str) -> dict:
    from app.services.ocr import extract_text
    from app.services.search_index import index_file_version

    async with async_session_maker() as db:
        result = await db.execute(select(IndexingJob).where(IndexingJob.id == uuid.UUID(indexing_job_id)))
        job = result.scalar_one_or_none()
        if not job:
            return {"indexing_job_id": indexing_job_id, "status": "missing"}
        job.status = "running"
        await db.commit()

        version_result = await db.execute(select(FileVersion).where(FileVersion.id == job.file_version_id))
        version = version_result.scalar_one_or_none()
        if not version:
            job.status = "failed"
            job.error_message = "File version not found"
            job.completed_at = datetime.utcnow()
            await db.commit()
            return {"indexing_job_id": indexing_job_id, "status": "failed"}

        client = get_minio_client()
        obj = client.get_object(Bucket=get_bucket(), Key=version.storage_key)
        try:
            data = obj.read()
        finally:
            obj.close()

        try:
            text = await extract_text(str(version.storage_key), "text/plain", data)
            job.extracted_text = text
            job.status = "completed"
            job.completed_at = datetime.utcnow()
            await index_file_version(db, version.id)
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            job.completed_at = datetime.utcnow()
        await db.commit()
        return {"indexing_job_id": indexing_job_id, "status": job.status}
