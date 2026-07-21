"""Detailed system health endpoints."""

from pathlib import Path

import boto3
import redis
from botocore.config import Config
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.config import settings

router = APIRouter(prefix="/system", tags=["system"])


def ok(message: str, **details):
    return {"status": "ok", "message": message, "details": details}


def error(message: str, **details):
    return {"status": "error", "message": message, "details": details}


async def check_database(db: AsyncSession):
    try:
        await db.execute(text("SELECT 1"))
        return ok("Database connection succeeded")
    except Exception:
        return error("Database is unavailable")


def check_minio():
    try:
        client = boto3.client(
            "s3",
            endpoint_url=settings.MINIO_ENDPOINT if settings.MINIO_ENDPOINT.startswith(("http://", "https://")) else f"http://{settings.MINIO_ENDPOINT}",
            aws_access_key_id=settings.MINIO_ACCESS_KEY,
            aws_secret_access_key=settings.MINIO_SECRET_KEY,
            config=Config(signature_version="s3v4", connect_timeout=1, read_timeout=1, retries={"max_attempts": 1}),
        )
        client.head_bucket(Bucket=settings.MINIO_BUCKET)
        return ok("MinIO bucket is reachable", bucket=settings.MINIO_BUCKET)
    except Exception:
        return error("Object storage is unavailable", bucket=settings.MINIO_BUCKET)


def check_redis():
    try:
        client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)
        client.ping()
        client.close()
        return ok("Redis broker is reachable")
    except Exception:
        return error("Redis is unavailable")


def check_celery(redis_check):
    if redis_check["status"] != "ok":
        return {"status": "degraded", "message": "Celery broker is unavailable", "details": redis_check.get("details", {})}
    return ok("Celery broker is reachable")


async def check_opensearch():
    try:
        from app.core.opensearch import get_opensearch_client
    except Exception:
        return {"status": "degraded", "message": "OpenSearch client is unavailable", "details": {}}
    client = get_opensearch_client(request_timeout=1, max_retries=0)
    try:
        health = await client.cluster.health()
        return ok("OpenSearch cluster is reachable", cluster_status=health.get("status"))
    except Exception:
        return error("OpenSearch is unavailable")
    finally:
        await client.close()


def check_migrations():
    versions_dir = Path(__file__).resolve().parents[3] / "alembic" / "versions"
    try:
        revisions = sorted(path.name for path in versions_dir.glob("*.py") if path.name != "__init__.py")
        if not revisions:
            return {"status": "degraded", "message": "No Alembic revisions found", "details": {"revision_count": 0}}
        return ok("Alembic revisions are present", revision_count=len(revisions), latest_revision=revisions[-1])
    except Exception:
        return error("Migration status is unavailable")


@router.get("/health")
async def detailed_system_health(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
):
    redis_check = check_redis()
    checks = {
        "database": await check_database(db),
        "minio": check_minio(),
        "redis": redis_check,
        "celery": check_celery(redis_check),
        "opensearch": await check_opensearch(),
        "migrations": check_migrations(),
    }
    status = "healthy" if all(item["status"] == "ok" for item in checks.values()) else "degraded"
    return {"status": status, "checks": checks}
