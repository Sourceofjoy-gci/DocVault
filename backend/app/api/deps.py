"""API dependency injection."""

import datetime
import hashlib
from uuid import UUID
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.core.api_token_scopes import required_scope_for_request
from app.db.session import async_session_maker
from app.models import User
import app.models as models
from app.services import rbac
from app.services.sessions import session_is_expired

security = HTTPBearer()


async def get_db() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> User:
    token = credentials.credentials
    payload = decode_access_token(token)
    if not payload:
        if not token.startswith("dv_"):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        token_result = await db.execute(select(models.ApiToken).where(models.ApiToken.token_hash == token_hash))
        api_token = token_result.scalar_one_or_none()
        if not api_token or api_token.revoked_at is not None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API token")
        if api_token.expires_at and api_token.expires_at < datetime.datetime.utcnow():
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API token expired")
        result = await db.execute(select(User).where(User.id == api_token.user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
        api_token.last_used_at = datetime.datetime.utcnow()
        await db.commit()
        request.state.auth_method = "api_token"
        request.state.api_token_scopes = list(api_token.scopes or [])
        request.state.api_token_id = str(api_token.id)
        request.state.api_token_expires_at = api_token.expires_at
        required_scope = required_scope_for_request(request.method, request.url.path)
        scopes = set(request.state.api_token_scopes)
        if required_scope and "*" not in scopes and required_scope not in scopes:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"API token requires scope {required_scope}",
            )
        return user
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token payload")
    try:
        uuid_id = UUID(user_id)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token payload")
    session_id = payload.get("sid")
    if not session_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Access token is not bound to a session")
    try:
        uuid_session_id = UUID(session_id)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token session")
    session_result = await db.execute(
        select(models.RefreshSession).where(
            models.RefreshSession.id == uuid_session_id,
            models.RefreshSession.user_id == uuid_id,
        )
    )
    refresh_session = session_result.scalar_one_or_none()
    if (
        refresh_session is None
        or refresh_session.revoked_at is not None
        or session_is_expired(refresh_session)
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session is no longer active")
    result = await db.execute(select(User).where(User.id == uuid_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    request.state.auth_method = "jwt"
    request.state.api_token_scopes = ["*"]
    return user


async def get_current_active_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Inactive user")
    if getattr(user, "must_change_password", False):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password change required")
    return user


def require_role(role: str):
    async def checker(
        user: User = Depends(get_current_active_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        if user.role == role or user.role == "admin":
            return user
        if role == "admin" and "system_administrator" in await rbac.effective_role_slugs(db, user):
            return user
        else:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user
    return checker


async def is_records_administrator(db: AsyncSession, user: User) -> bool:
    roles = await rbac.effective_role_slugs(db, user)
    return bool(roles & rbac.ALL_RECORD_ROLES)


async def require_records_administrator(
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Require a business data-governance role, never a technical admin role."""
    if await is_records_administrator(db, user):
        return user
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Records administration role required")
