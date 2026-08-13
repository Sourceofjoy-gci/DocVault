"""PostgreSQL-only proof for identity transaction serialization."""

import asyncio
import os

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models as models
from app.api.deps import get_db
from app.api.v1.auth import router as auth_router
from app.services.admin_bootstrap import bootstrap_admin


POSTGRES_TEST_URL = os.environ.get("POSTGRES_TEST_URL")
pytestmark = pytest.mark.skipif(
    not POSTGRES_TEST_URL,
    reason="POSTGRES_TEST_URL is required for PostgreSQL concurrency tests",
)


@pytest_asyncio.fixture
async def postgres_sessions():
    engine = create_async_engine(POSTGRES_TEST_URL, pool_size=8, max_overflow=0)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as connection:
        revision = (await connection.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
        assert revision == "029_station_scope_constraints"
        await connection.execute(text(
            "TRUNCATE refresh_sessions, audit_entries, user_roles, role_permissions, "
            "permissions, roles, users CASCADE"
        ))
    try:
        yield maker
    finally:
        await engine.dispose()


def identity_app(session_maker) -> FastAPI:
    app = FastAPI()
    app.include_router(auth_router, prefix="/api/v1")

    async def postgres_db():
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = postgres_db
    return app


@pytest.mark.asyncio
async def test_concurrent_refresh_rotates_exactly_once(postgres_sessions):
    app = identity_app(postgres_sessions)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.post(
            "/api/v1/auth/register",
            json={"email": "postgres-refresh@test.com", "password": "password123"},
        )).status_code == 201
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "postgres-refresh@test.com", "password": "password123"},
        )
    refresh_cookie = login.cookies["refresh_token"]

    async def rotate_once():
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={"refresh_token": refresh_cookie},
        ) as concurrent_client:
            return await concurrent_client.post("/api/v1/auth/refresh")

    first, second = await asyncio.gather(rotate_once(), rotate_once())
    assert sorted([first.status_code, second.status_code]) == [200, 401]

    async with postgres_sessions() as db:
        sessions = list((await db.execute(
            select(models.RefreshSession).order_by(models.RefreshSession.created_at)
        )).scalars().all())
    assert len(sessions) == 2
    original, replacement = sessions
    assert original.replaced_by_id == replacement.id
    assert original.reuse_detected_at is not None
    assert original.revoked_at is not None
    assert replacement.revoked_at is not None


@pytest.mark.asyncio
async def test_concurrent_admin_bootstrap_creates_exactly_one_admin(postgres_sessions):
    async def bootstrap(email: str):
        async with postgres_sessions() as db:
            return await bootstrap_admin(
                db,
                email=email,
                password="unique-temporary-password-123",
                display_name=email.split("@")[0],
            )

    results = await asyncio.gather(
        bootstrap("postgres-admin-one@test.com"),
        bootstrap("postgres-admin-two@test.com"),
        return_exceptions=True,
    )
    assert sum(isinstance(result, models.User) for result in results) == 1
    failures = [result for result in results if isinstance(result, Exception)]
    assert len(failures) == 1
    assert isinstance(failures[0], RuntimeError)
    assert "already completed" in str(failures[0])

    async with postgres_sessions() as db:
        admin_count = (await db.execute(
            select(func.count()).select_from(models.User).where(models.User.role == "admin")
        )).scalar_one()
        audit_count = (await db.execute(
            select(func.count()).select_from(models.AuditEntry).where(
                models.AuditEntry.action == "admin.bootstrap"
            )
        )).scalar_one()
    assert admin_count == 1
    assert audit_count == 1
