"""Celery database connections must not cross asyncio event-loop boundaries."""

from sqlalchemy.pool import NullPool

from app.db.session import engine as api_engine
from app.tasks import audit as audit_tasks
from app.tasks import files as file_tasks
from app.tasks.db import task_engine, task_session_maker


def test_celery_engine_does_not_reuse_connections_between_event_loops():
    assert isinstance(task_engine.pool, NullPool)


def test_api_engine_keeps_its_request_connection_pool():
    assert not isinstance(api_engine.pool, NullPool)


def test_database_backed_tasks_use_the_celery_session_factory():
    assert file_tasks.task_session_maker is task_session_maker
    assert audit_tasks.task_session_maker is task_session_maker
