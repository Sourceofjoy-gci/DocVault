from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select

from app.models import AuditEntry, User
from app.services import admin_bootstrap
from app.services.admin_bootstrap import bootstrap_admin


@pytest.mark.asyncio
async def test_bootstrap_admin_is_one_time_audited_and_requires_password_change(client, db_session):
    admin = await bootstrap_admin(
        db_session,
        email="first-admin@test.com",
        password="temporary-unique-password-123",
        display_name="First Admin",
    )
    assert admin.role == "admin"
    assert admin.must_change_password is True
    audit = (await db_session.execute(select(AuditEntry).where(AuditEntry.action == "admin.bootstrap"))).scalar_one()
    assert audit.user_id == admin.id

    with pytest.raises(RuntimeError, match="already completed"):
        await bootstrap_admin(
            db_session,
            email="second-admin@test.com",
            password="another-unique-password-456",
            display_name="Second Admin",
        )


@pytest.mark.asyncio
async def test_bootstrap_admin_acquires_postgres_transaction_lock_before_checks():
    db = MagicMock()
    db.get_bind.return_value.dialect.name = "postgresql"
    db.execute = AsyncMock()

    await admin_bootstrap._acquire_bootstrap_lock(db)

    statement = db.execute.await_args.args[0]
    assert "pg_advisory_xact_lock" in str(statement)
    assert db.execute.await_args.args[1] == {
        "lock_id": admin_bootstrap.ADMIN_BOOTSTRAP_LOCK_ID,
    }


@pytest.mark.asyncio
async def test_bootstrap_admin_rejects_duplicate_email_without_partial_admin(client, db_session):
    db_session.add(
        User(
            email="existing-user@test.com",
            password_hash="not-used",
            display_name="Existing User",
            role="viewer",
            is_active=True,
        )
    )
    await db_session.commit()

    with pytest.raises(RuntimeError, match="email already exists"):
        await bootstrap_admin(
            db_session,
            email="existing-user@test.com",
            password="temporary-unique-password-123",
            display_name="Duplicate User",
        )

    admins = (await db_session.execute(select(User).where(User.role == "admin"))).scalars().all()
    audits = (
        await db_session.execute(select(AuditEntry).where(AuditEntry.action == "admin.bootstrap"))
    ).scalars().all()
    assert admins == []
    assert audits == []
