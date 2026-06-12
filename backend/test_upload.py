"""Manual upload debug script.

Pytest imports files named ``test_*.py`` during discovery. This script mutates
app model bindings for an ad hoc upload check, so skip it during test runs.
"""

if __name__ != "__main__":
    import pytest

    pytest.skip("manual debug script", allow_module_level=True)

import asyncio
import io
import sys
from httpx import AsyncClient, ASGITransport
from sqlalchemy.orm import DeclarativeBase, mapped_column, Mapped
from sqlalchemy.pool import StaticPool
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
import uuid, datetime
import app.models

class _Base(DeclarativeBase):
    __allow_unmapped__ = True

class _User(_Base):
    __tablename__ = 'users'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(unique=True, index=True)
    password_hash: Mapped[str] = mapped_column()
    display_name: Mapped[str] = mapped_column()
    role: Mapped[str] = mapped_column(default='editor')
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)

class _Workspace(_Base):
    __tablename__ = 'workspaces'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    type: Mapped[str] = mapped_column()
    owner_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)

class _Folder(_Base):
    __tablename__ = 'folders'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    parent_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column()
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)

class _FileRecord(_Base):
    __tablename__ = 'file_records'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    mime_type: Mapped[str] = mapped_column()
    size_bytes: Mapped[int] = mapped_column()
    hash_sha256: Mapped[str] = mapped_column()
    folder_id: Mapped[uuid.UUID] = mapped_column()
    uploaded_by: Mapped[uuid.UUID] = mapped_column()
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)

class _Tag(_Base):
    __tablename__ = 'tags'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(unique=True, index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)

class _LegalHold(_Base):
    __tablename__ = 'legal_holds'
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column()
    reason: Mapped[str] = mapped_column()
    placed_by_id: Mapped[uuid.UUID] = mapped_column()
    placed_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    released_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)

app.models.User = _User
app.models.__dict__['User'] = _User
app.models.Workspace = _Workspace
app.models.__dict__['Workspace'] = _Workspace
app.models.Folder = _Folder
app.models.__dict__['Folder'] = _Folder
app.models.FileRecord = _FileRecord
app.models.__dict__['FileRecord'] = _FileRecord
app.models.Tag = _Tag
app.models.__dict__['Tag'] = _Tag
app.models.LegalHold = _LegalHold
app.models.__dict__['LegalHold'] = _LegalHold

from app.main import app as fastapi_app
from app.api.deps import get_db as app_get_db

async def override_get_db():
    engine = create_async_engine('sqlite+aiosqlite:///:memory:', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(_Base.metadata.create_all)
    async_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_maker() as session:
        yield session

async def test():
    fastapi_app.dependency_overrides[app_get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url='http://test') as ac:
        await ac.post('/api/v1/auth/register', json={'email': 'x@x.com', 'password': 'password123', 'display_name': 'X'})
        login_resp = await ac.post('/api/v1/auth/login', params={'email': 'x@x.com', 'password': 'password123'})
        print(f'Login status: {login_resp.status_code}', file=sys.stderr)
        print(f'Login body: {login_resp.text[:200]}', file=sys.stderr)
        if login_resp.status_code != 200:
            return
        token = login_resp.json()['access_token']
        headers = {'Authorization': f'Bearer {token}'}
        ws_resp = await ac.post('/api/v1/workspaces', json={'name': 'W', 'type': 'personal'}, headers=headers)
        ws_id = ws_resp.json()['id']
        folder_resp = await ac.post('/api/v1/folders', json={'name': 'F', 'workspace_id': ws_id}, headers=headers)
        folder_id = folder_resp.json()['id']
        sys.stderr.write(f'folder_id={folder_id}\n')
        resp = await ac.post(
            '/api/v1/files/upload',
            files={'file': ('hello.txt', io.BytesIO(b'Hello!'), 'text/plain')},
            data={'folder_id': folder_id},
            headers=headers,
        )
        sys.stderr.write(f'Status={resp.status_code}\n')
        sys.stderr.write(f'Body={resp.text[:1000]}\n')

asyncio.run(test())
