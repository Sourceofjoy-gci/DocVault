"""Pytest configuration and fixtures."""

import pytest
import asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.session import engine, async_session_maker
from app.models import Base


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="function")
async def db_session():
    async with async_session_maker() as session:
        yield session


@pytest.fixture(scope="function")
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac