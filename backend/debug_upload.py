"""Minimal debug script for file upload 404."""
import asyncio
import io
import sys
import os
os.chdir(r'C:\Users\sourc\Downloads\Vault\docuvault\backend')
sys.path.insert(0, '.')

import tests.conftest as cf
import app.models

from app.main import app as fastapi_app
from app.api.deps import get_db as app_get_db
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

_test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=cf.StaticPool,
)
am = app.models
am.User = cf.User
am.__dict__['User'] = cf.User
am.Workspace = cf.Workspace
am.__dict__['Workspace'] = cf.Workspace
am.Folder = cf.Folder
am.__dict__['Folder'] = cf.Folder
am.FileRecord = cf.FileRecord
am.__dict__['FileRecord'] = cf.FileRecord

from tests.conftest import Base
_test_session_maker = None

async def setup_db():
    global _test_session_maker
    async with _test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    _test_session_maker = async_sessionmaker(_test_engine, class_=cf.AsyncSession, expire_on_commit=False)

async def override_get_db():
    global _test_session_maker
    async with _test_session_maker() as session:
        yield session

async def test():
    await setup_db()
    fastapi_app.dependency_overrides[app_get_db] = override_get_db

    # Import AFTER patching models
    import app.api.v1.files as files_mod
    import tests.test_file as tf_mod
    mock_minio = tf_mod.MockMinIOClient()
    files_mod.get_minio_client = lambda: mock_minio
    files_mod.get_bucket = lambda: "docuvault"

    sys.stderr.write(f'files_mod.Folder is cf.Folder: {files_mod.Folder is cf.Folder}\n')

    from httpx import AsyncClient, ASGITransport
    async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url='http://test') as ac:
        await ac.post('/api/v1/auth/register', json={'email': 'e@e.com', 'password': 'password123', 'display_name': 'E'})
        login = await ac.post('/api/v1/auth/login', params={'email': 'e@e.com', 'password': 'password123'})
        token = login.json()['access_token']
        headers = {'Authorization': f'Bearer {token}'}
        ws = await ac.post('/api/v1/workspaces', json={'name': 'WS', 'type': 'personal'}, headers=headers)
        ws_id = ws.json()['id']
        fld = await ac.post('/api/v1/folders', json={'name': 'F', 'workspace_id': ws_id}, headers=headers)
        folder_id = fld.json()['id']
        sys.stderr.write(f'folder_id={folder_id}\n')

        resp = await ac.post(
            '/api/v1/files/upload',
            files={'file': ('hello.txt', io.BytesIO(b'Hello!'), 'text/plain')},
            data={'folder_id': folder_id},
            headers=headers,
        )
        sys.stderr.write(f'UP {resp.status_code} {resp.text[:300]}\n')

        # Direct DB query
        async with _test_session_maker() as session:
            from uuid import UUID
            from sqlalchemy import select
            result = await session.execute(select(cf.Folder).where(cf.Folder.id == UUID(folder_id)))
            folder = result.scalar_one_or_none()
            sys.stderr.write(f'Direct query: folder={folder}, is_deleted={folder.is_deleted if folder else None}\n')

            all_result = await session.execute(select(cf.Folder))
            all_folders = all_result.scalars().all()
            sys.stderr.write(f'All folders: {[(str(f.id), f.name, f.is_deleted) for f in all_folders]}\n')

asyncio.run(test())