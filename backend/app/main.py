"""DocuVault backend application."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from sqlalchemy import text
from starlette.responses import Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.config import settings
from app.services.abuse_limits import AbuseLimitMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("DocuVault API starting up...")
    yield
    print("DocuVault API shutting down...")


app = FastAPI(
    title="DocuVault API",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
app.add_middleware(
    AbuseLimitMiddleware,
    enabled=settings.ABUSE_LIMITS_ENABLED,
    trusted_proxy_cidrs=settings.TRUSTED_PROXY_CIDRS,
)

from app.api.v1 import router as api_v1_router

app.include_router(api_v1_router, prefix="/api/v1")


# ── Health & Metrics ─────────────────────────────────────────────────────────────

REQUEST_COUNT = Counter(
    "docuvault_http_requests_total",
    "Total HTTP request count",
    ["method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "docuvault_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)
ACTIVE_FILES = Gauge(
    "docuvault_active_files",
    "Number of non-deleted file records",
)


@app.get("/health")
async def health():
    """Liveness probe — returns 200 if the process is alive."""
    return {"status": "healthy"}


@app.get("/ready")
async def ready():
    """Readiness probe — checks DB and MinIO connectivity."""
    from app.db.session import async_session_maker
    from app.core.storage import get_minio_client, get_bucket
    from app.config import settings
    checks = {"db": "unknown", "minio": "unknown"}
    # DB check
    try:
        async with async_session_maker() as db:
            await db.execute(text("SELECT 1"))
        checks["db"] = "ok"
    except Exception:
        checks["db"] = "unavailable"
    # MinIO check
    try:
        client = get_minio_client()
        client.head_bucket(Bucket=settings.MINIO_BUCKET)
        checks["minio"] = "ok"
    except Exception:
        checks["minio"] = "unavailable"
    all_ok = checks["db"] == "ok" and checks["minio"] == "ok"
    return {"status": "ready" if all_ok else "degraded", "checks": checks}


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
