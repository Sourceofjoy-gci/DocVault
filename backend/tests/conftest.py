"""Pytest configuration and fixtures."""

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.db.session import async_session_maker
from app.models import Base, User
from sqlalchemy import delete


@pytest_asyncio.fixture(scope="function")
async def client(db_session):
    """HTTP client with clean user table before each test."""
    # Clean users table before test
    await db_session.execute(delete(User))
    await db_session.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture(scope="function")
async def db_session():
    async with async_session_maker() as session:
        yield session