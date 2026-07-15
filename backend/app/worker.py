from celery import Celery

from app.config import settings

celery_app = Celery(
    "docuvault",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.audit", "app.tasks.files", "app.tasks.backups"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "reconcile-malware-scans": {
            "task": "files.reconcile_malware_scans",
            "schedule": 300.0,
        },
        "expire-upload-sessions": {
            "task": "files.expire_upload_sessions",
            "schedule": 3600.0,
        },
        "reconcile-ocr-jobs": {
            "task": "files.reconcile_ocr_jobs",
            "schedule": 300.0,
        },
    },
)


@celery_app.task(name="app.worker.ping")
def ping():
    return {"status": "pong"}
