import pytest
import asyncio
import sys
from httpx import AsyncClient, ASGITransport

from app.main import app as fastapi_app
from app.api.deps import get_db as app_get_db
from sqlalchemy import select, and_
from uuid import UUID

import tests.conftest as conftest

@pytest.mark.asyncio
async def test_folder_creation(client):
    """Reproduce folder creation and direct DB query."""
    # register
    await client.post('/api/v1/auth/register', json={'email': 'z@z.com', 'password': 'password123', 'display_name': 'Z'})
    login = await client.post('/api/v1/auth/login', params={'email': 'z@z.com', 'password': 'password123'})
    token = login.json()['access_token']
    headers = {'Authorization': f'Bearer {token}'}

    # workspace
    ws = await client.post('/api/v1/workspaces', json={'name': 'WS2', 'type': 'personal'}, headers=headers)
    ws_id = ws.json()['id']

    # folder
    fld = await client.post('/api/v1/folders', json={'name': 'F2', 'workspace_id': ws_id}, headers=headers)
    sys.stderr.write(f'FLD status={fld.status_code} body={fld.text[:300]}\n')
    folder_id = fld.json()['id']
    sys.stderr.write(f'folder_id={folder_id!r} type={type(folder_id)}\n')

    # Use the db_session from conftest
    async with conftest._test_session_maker() as session:
        from app.models import Folder
        result = await session.execute(select(Folder).where(Folder.id == UUID(folder_id)))
        folder = result.scalar_one_or_none()
        sys.stderr.write(f'Direct query folder={folder} type={type(folder)}\n')
        if folder:
            sys.stderr.write(f'folder.is_deleted={folder.is_deleted} folder.name={folder.name}\n')

        result2 = await session.execute(
            select(Folder).where(
                and_(Folder.id == UUID(folder_id), Folder.is_deleted == False)
            )
        )
        folder2 = result2.scalar_one_or_none()
        sys.stderr.write(f'Query with is_deleted=False folder={folder2}\n')