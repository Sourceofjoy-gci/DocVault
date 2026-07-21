import datetime
import uuid
from types import SimpleNamespace

from app.services.sessions import session_is_expired
from app.services.sessions import refresh_session_for_update_query
from app.models import RefreshSession
from sqlalchemy.dialects import postgresql


def test_session_expiry_accepts_timezone_aware_database_values():
    session = SimpleNamespace(expires_at=datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=1))
    assert session_is_expired(session) is True


def test_refresh_rotation_query_locks_session_row_in_postgresql():
    statement = refresh_session_for_update_query(uuid.uuid4())
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in sql
