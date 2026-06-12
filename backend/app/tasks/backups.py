"""Backup and restore task wrappers."""

from app.worker import celery_app


@celery_app.task(name="app.tasks.backups.run_backup_job")
def run_backup_job(job_id: str) -> dict:
    return {"job_id": job_id, "queued": True, "operation": "backup"}


@celery_app.task(name="app.tasks.backups.run_restore_job")
def run_restore_job(job_id: str) -> dict:
    return {"job_id": job_id, "queued": True, "operation": "restore"}
