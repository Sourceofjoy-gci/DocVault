"""Import task stubs."""

from app.worker import celery_app


@celery_app.task(name="app.tasks.imports.run_import_job")
def run_import_job(job_id: str) -> dict:
    return {"job_id": job_id, "queued": True}
