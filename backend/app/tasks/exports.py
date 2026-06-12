"""Export task stubs."""

from app.worker import celery_app


@celery_app.task(name="app.tasks.exports.run_export_job")
def run_export_job(job_id: str) -> dict:
    return {"job_id": job_id, "queued": True}
