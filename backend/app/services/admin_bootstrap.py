"""One-time production administrator bootstrap."""

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models
from app.core import hash_password
from app.services import rbac


# Stable, application-specific signed bigint for PostgreSQL's advisory-lock namespace.
ADMIN_BOOTSTRAP_LOCK_ID = 0x444F43555641554C


async def _acquire_bootstrap_lock(db: AsyncSession) -> None:
    """Serialize bootstrap transactions in PostgreSQL.

    SQLite remains lock-free so the lightweight unit-test database can exercise
    the rest of the bootstrap behavior.
    """
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": ADMIN_BOOTSTRAP_LOCK_ID},
        )


async def bootstrap_admin(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    display_name: str,
):
    if len(password) < 16:
        raise ValueError("Bootstrap password must be at least 16 characters")

    # RBAC initialization may commit when a new database is first provisioned,
    # which releases transaction-scoped locks. Acquire both before it (to avoid
    # concurrent seeding) and after it (to protect the one-time admin check).
    await _acquire_bootstrap_lock(db)
    await rbac.ensure_default_rbac(db)
    await _acquire_bootstrap_lock(db)

    existing = await db.execute(select(models.User).where(models.User.role == "admin"))
    if existing.scalars().first() is not None:
        raise RuntimeError("Administrator bootstrap already completed")
    duplicate = await db.execute(select(models.User).where(models.User.email == email))
    if duplicate.scalar_one_or_none() is not None:
        raise RuntimeError("Bootstrap email already exists")

    user = models.User(
        email=email,
        password_hash=hash_password(password),
        display_name=display_name,
        role="admin",
        is_active=True,
        must_change_password=True,
    )
    db.add(user)
    await db.flush()
    await rbac.assign_role_to_user(
        db,
        target_user_id=user.id,
        role_slug="system_administrator",
        assigned_by=user.id,
    )
    db.add(models.AuditEntry(
        user_id=user.id,
        action="admin.bootstrap",
        resource_type="user",
        resource_id=user.id,
        metadata_={"email": email, "forced_password_change": True},
    ))
    await db.commit()
    await db.refresh(user)
    return user
