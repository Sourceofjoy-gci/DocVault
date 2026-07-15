"""File processing Celery tasks."""

import asyncio
import logging
import time
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select

from app.worker import celery_app
from app.config import settings
from app.db.session import async_session_maker
from app.models import AuditEntry, FileRecord, FileVersion, IndexingJob, UploadSession
from app.core.storage import get_bucket, get_minio_client
from app.services.malware_scanner import ClamAVScanner, MalwareScanError

logger = logging.getLogger(__name__)


@celery_app.task(
    name="files.virus_scan",
    autoretry_for=(MalwareScanError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
)
def task_virus_scan(file_version_id: str) -> dict:
    """Stream an immutable object to ClamAV and persist a fail-closed verdict."""
    logger.info("Virus scan requested for file_version_id=%s", file_version_id)
    result = asyncio.run(_scan_file_version(file_version_id))
    logger.info(
        "Virus scan complete for file_version_id=%s result=%s",
        file_version_id,
        result["scan_result"],
    )
    return result


def _scan_storage_object(storage_key: str):
    client = get_minio_client()
    obj = client.get_object(Bucket=get_bucket(), Key=storage_key)
    try:
        def chunks():
            while True:
                chunk = obj.read(64 * 1024)
                if not chunk:
                    break
                yield chunk

        return ClamAVScanner().scan_chunks(chunks())
    finally:
        obj.close()


async def _scan_file_version(file_version_id: str) -> dict:
    async with async_session_maker() as db:
        res = await db.execute(
            select(FileVersion)
            .where(FileVersion.id == uuid.UUID(file_version_id))
            .with_for_update()
        )
        version = res.scalar_one_or_none()
        if not version:
            return {"file_version_id": file_version_id, "scan_result": "missing"}
        if version.virus_scan_status not in {"pending", "scan_error"}:
            return {
                "file_version_id": file_version_id,
                "scan_result": version.virus_scan_status or "not_pending",
            }
        previous_status = version.virus_scan_status
        storage_key = version.storage_key
        version_id = version.id
        file_id = version.file_id
        version.virus_scan_status = "scanning"
        version.virus_scan_at = datetime.utcnow()
        await db.commit()
        await db.refresh(version)
        claim_started_at = version.virus_scan_at
        try:
            result = await asyncio.to_thread(_scan_storage_object, storage_key)
        except Exception as exc:
            failed_result = await db.execute(
                select(FileVersion)
                .where(FileVersion.id == version_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            failed_version = failed_result.scalar_one_or_none()
            if (
                failed_version
                and failed_version.virus_scan_status == "scanning"
                and failed_version.virus_scan_at == claim_started_at
            ):
                file_result = await db.execute(
                    select(FileRecord).where(FileRecord.id == file_id).with_for_update()
                )
                file_record = file_result.scalar_one_or_none()
                failed_version.virus_scan_status = "scan_error"
                failed_version.virus_scan_at = datetime.utcnow()
                if file_record:
                    file_record.lifecycle_state = "quarantined"
                db.add(
                    AuditEntry(
                        action="security.malware_scan_error",
                        resource_type="file",
                        resource_id=file_id,
                        metadata_={"version_id": str(version_id), "error_type": type(exc).__name__},
                    )
                )
                await db.commit()
            else:
                await db.rollback()
            logger.exception("Malware scan failed for file_version_id=%s", file_version_id)
            if isinstance(exc, MalwareScanError):
                raise
            raise MalwareScanError(str(exc)) from exc

        final_result = await db.execute(
            select(FileVersion)
            .where(FileVersion.id == version_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        final_version = final_result.scalar_one_or_none()
        if (
            not final_version
            or final_version.virus_scan_status != "scanning"
            or final_version.virus_scan_at != claim_started_at
        ):
            await db.rollback()
            return {"file_version_id": file_version_id, "scan_result": "superseded"}
        file_result = await db.execute(
            select(FileRecord).where(FileRecord.id == file_id).with_for_update()
        )
        file_record = file_result.scalar_one_or_none()
        final_version.virus_scan_status = result.status
        final_version.virus_scan_at = datetime.utcnow()
        if file_record:
            if result.status == "infected":
                file_record.lifecycle_state = "quarantined"
            elif (
                result.status == "clean"
                and previous_status == "scan_error"
                and file_record.lifecycle_state == "quarantined"
                and file_record.current_version_id == version_id
            ):
                blocking_result = await db.execute(
                    select(FileVersion.id)
                    .where(
                        FileVersion.file_id == file_id,
                        FileVersion.id != version_id,
                        FileVersion.virus_scan_status.in_(
                            ("infected", "quarantined", "scan_error", "scanning")
                        ),
                    )
                    .limit(1)
                )
                if blocking_result.scalar_one_or_none() is None:
                    file_record.lifecycle_state = "active"
        db.add(
            AuditEntry(
                action=f"security.malware_scan_{result.status}",
                resource_type="file",
                resource_id=file_id,
                metadata_={
                    "version_id": str(version_id),
                    "signature": result.signature,
                },
            )
        )
        await db.commit()
        return {
            "file_version_id": file_version_id,
            "scan_result": result.status,
            "signature": result.signature,
        }


async def _stale_malware_scan_ids(*, limit: int = 100) -> list[str]:
    """Return bounded fail-closed scan work that needs durable re-dispatch."""
    now = datetime.utcnow()
    pending_before = now - timedelta(minutes=5)
    error_before = now - timedelta(minutes=15)
    scanning_before = now - timedelta(minutes=15)
    async with async_session_maker() as db:
        result = await db.execute(
            select(FileVersion)
            .where(
                or_(
                    and_(
                        FileVersion.virus_scan_status == "pending",
                        FileVersion.created_at <= pending_before,
                    ),
                    and_(
                        FileVersion.virus_scan_status == "scan_error",
                        FileVersion.virus_scan_at <= error_before,
                    ),
                    and_(
                        FileVersion.virus_scan_status == "scanning",
                        FileVersion.virus_scan_at <= scanning_before,
                    ),
                )
            )
            .order_by(FileVersion.created_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        versions = list(result.scalars().all())
        for version in versions:
            if version.virus_scan_status == "scanning":
                version.virus_scan_status = "scan_error"
                version.virus_scan_at = now
        await db.commit()
        return [str(version.id) for version in versions]


@celery_app.task(name="files.reconcile_malware_scans")
def task_reconcile_malware_scans() -> dict:
    """Re-dispatch scan work left pending by broker or scanner outages."""
    file_version_ids = asyncio.run(_stale_malware_scan_ids())
    for file_version_id in file_version_ids:
        task_virus_scan.delay(file_version_id)
    if file_version_ids:
        logger.warning("Re-dispatched %d stale malware scans", len(file_version_ids))
    return {"dispatched": len(file_version_ids)}


async def _expire_stale_upload_sessions(*, limit: int = 100) -> int:
    """Release quota and staged objects for inactive resumable uploads."""
    cutoff = datetime.utcnow() - timedelta(hours=24)
    async with async_session_maker() as db:
        result = await db.execute(
            select(UploadSession)
            .where(
                UploadSession.status == "active",
                UploadSession.updated_at <= cutoff,
            )
            .order_by(UploadSession.updated_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        sessions = list(result.scalars().all())
        if not sessions:
            return 0
        client = get_minio_client()
        bucket = get_bucket()
        for upload_session in sessions:
            for index in upload_session.uploaded_chunks or []:
                client.delete_object(
                    Bucket=bucket,
                    Key=f"uploads/{upload_session.id}/{index}",
                )
            upload_session.status = "expired"
        await db.commit()
        return len(sessions)


@celery_app.task(name="files.expire_upload_sessions")
def task_expire_upload_sessions() -> dict:
    expired = asyncio.run(_expire_stale_upload_sessions())
    if expired:
        logger.info("Expired %d stale resumable upload sessions", expired)
    return {"expired": expired}


async def _stale_ocr_job_ids(*, limit: int = 100) -> list[str]:
    """Recover OCR jobs stranded by broker failure or worker death."""
    now = datetime.utcnow()
    queued_before = now - timedelta(minutes=5)
    running_before = now - timedelta(minutes=30)
    async with async_session_maker() as db:
        result = await db.execute(
            select(IndexingJob)
            .where(
                IndexingJob.job_type == "ocr",
                or_(
                    and_(IndexingJob.status == "queued", IndexingJob.updated_at <= queued_before),
                    and_(IndexingJob.status == "running", IndexingJob.updated_at <= running_before),
                ),
            )
            .order_by(IndexingJob.updated_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        jobs = list(result.scalars().all())
        for job in jobs:
            if job.status == "running":
                job.status = "queued"
                job.error_message = "Requeued after stale worker lease"
        await db.commit()
        return [str(job.id) for job in jobs]


@celery_app.task(name="files.reconcile_ocr_jobs")
def task_reconcile_ocr_jobs() -> dict:
    job_ids = asyncio.run(_stale_ocr_job_ids())
    for job_id in job_ids:
        task_ocr_file.delay(job_id)
    if job_ids:
        logger.warning("Re-dispatched %d stale OCR jobs", len(job_ids))
    return {"dispatched": len(job_ids)}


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


@celery_app.task(
    name="files.index_file",
    autoretry_for=(MalwareScanError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
)
def task_index_file(file_version_id: str) -> dict:
    """Index a file version into OpenSearch."""
    logger.info("File indexing requested for file_version_id=%s", file_version_id)
    return asyncio.run(_index_file_version(file_version_id))


async def _index_file_version(file_version_id: str) -> dict:
    from app.services.search_index import index_file_version

    async with async_session_maker() as db:
        result = await db.execute(
            select(FileVersion).where(FileVersion.id == uuid.UUID(file_version_id))
        )
        version = result.scalar_one_or_none()
        if not version:
            return {"file_version_id": file_version_id, "indexed": False, "status": "missing"}
        if settings.MALWARE_SCAN_REQUIRED and version.virus_scan_status != "clean":
            raise MalwareScanError("Indexing is blocked until malware scanning is clean")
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
        result = await db.execute(
            select(IndexingJob)
            .where(IndexingJob.id == uuid.UUID(indexing_job_id))
            .with_for_update()
        )
        job = result.scalar_one_or_none()
        if not job:
            return {"indexing_job_id": indexing_job_id, "status": "missing"}
        if job.status != "queued":
            return {"indexing_job_id": indexing_job_id, "status": job.status}
        job.status = "running"
        await db.commit()
        await db.refresh(job)
        claim_updated_at = job.updated_at
        file_version_id = job.file_version_id

        async def locked_claim():
            claim_result = await db.execute(
                select(IndexingJob)
                .where(IndexingJob.id == uuid.UUID(indexing_job_id))
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            claimed_job = claim_result.scalar_one_or_none()
            if (
                not claimed_job
                or claimed_job.status != "running"
                or claimed_job.updated_at != claim_updated_at
            ):
                await db.rollback()
                return None
            return claimed_job

        async def fail_claim(message: str) -> dict:
            claimed_job = await locked_claim()
            if claimed_job is None:
                return {"indexing_job_id": indexing_job_id, "status": "superseded"}
            claimed_job.status = "failed"
            claimed_job.error_message = message
            claimed_job.completed_at = datetime.utcnow()
            await db.commit()
            return {"indexing_job_id": indexing_job_id, "status": "failed"}

        version_result = await db.execute(select(FileVersion).where(FileVersion.id == file_version_id))
        version = version_result.scalar_one_or_none()
        if not version:
            return await fail_claim("File version not found")
        if settings.MALWARE_SCAN_REQUIRED and version.virus_scan_status != "clean":
            return await fail_claim("OCR is blocked until malware scanning is clean")

        client = get_minio_client()
        obj = client.get_object(Bucket=get_bucket(), Key=version.storage_key)
        try:
            data = obj.read(settings.CLAMAV_MAX_STREAM_BYTES + 1)
        finally:
            obj.close()
        if len(data) > settings.CLAMAV_MAX_STREAM_BYTES:
            return await fail_claim("Object exceeds the configured processing limit")

        try:
            text = await extract_text(str(version.storage_key), "text/plain", data)
        except Exception as exc:
            return await fail_claim(str(exc))

        claimed_job = await locked_claim()
        if claimed_job is None:
            return {"indexing_job_id": indexing_job_id, "status": "superseded"}
        try:
            claimed_job.extracted_text = text
            claimed_job.status = "completed"
            claimed_job.completed_at = datetime.utcnow()
            await index_file_version(db, version.id)
        except Exception as exc:
            claimed_job.status = "failed"
            claimed_job.error_message = str(exc)
            claimed_job.completed_at = datetime.utcnow()
        await db.commit()
        return {"indexing_job_id": indexing_job_id, "status": claimed_job.status}
