"""Auth endpoints — register, login, refresh, logout, me."""

import datetime
import hashlib
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user, get_current_user
from app.core import hash_password, verify_password, create_access_token, create_refresh_token, decode_access_token
from app.config import settings
from app.models import AuditEntry, RefreshSession, User
from app.services import rbac
from app.services.sessions import (
    refresh_session_for_update_query,
    revoke_user_sessions,
    session_is_expired,
    utcnow,
)
from app.tasks.audit import log_audit

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str | None = None

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    password_change_required: bool = False
    account_email: str | None = None


class UserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    is_active: bool
    roles: list[str] = []
    role_slugs: list[str] = []
    permissions: list[str] = []

    model_config = {"from_attributes": True}


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def new_password_min_length(cls, value: str) -> str:
        if len(value) < 12:
            raise ValueError("Password must be at least 12 characters")
        return value


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        "refresh_token",
        token,
        max_age=settings.REFRESH_TOKEN_DAYS * 86400,
        httponly=True,
        secure=settings.APP_ENV in {"staging", "production"},
        samesite="strict",
        path=f"{settings.API_V1_PREFIX}/auth",
    )


def _delete_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        "refresh_token",
        path=f"{settings.API_V1_PREFIX}/auth",
        secure=settings.APP_ENV in {"staging", "production"},
        httponly=True,
        samesite="strict",
    )


def _refresh_unauthorized(detail: str) -> JSONResponse:
    response = JSONResponse({"detail": detail}, status_code=status.HTTP_401_UNAUTHORIZED)
    _delete_refresh_cookie(response)
    return response


async def _issue_session(db: AsyncSession, user: User) -> tuple[str, RefreshSession]:
    session = RefreshSession(
        user_id=user.id,
        token_hash="pending",
        expires_at=utcnow() + datetime.timedelta(days=settings.REFRESH_TOKEN_DAYS),
    )
    db.add(session)
    await db.flush()
    token = create_refresh_token(data={"sub": str(user.id), "sid": str(session.id)})
    session.token_hash = _token_hash(token)
    return token, session


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterRequest, db: AsyncSession = Depends(get_db)):
    if not settings.PUBLIC_REGISTRATION_ENABLED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Public registration is disabled")
    result = await db.execute(select(User).where(User.email == data.email))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    hashed = hash_password(data.password)
    user = User(
        email=data.email,
        password_hash=hashed,
        display_name=data.display_name or data.email.split("@")[0],
        role=settings.PUBLIC_REGISTRATION_ROLE,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    response: Response,
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        db.add(AuditEntry(
            user_id=getattr(user, "id", None), action="auth.login_failed", resource_type="user",
            resource_id=getattr(user, "id", None), ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"), metadata_={"email": str(body.email)},
        ))
        await db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    refresh_token, session = await _issue_session(db, user)
    access_token = create_access_token(data={"sub": str(user.id), "sid": str(session.id)})
    db.add(AuditEntry(
        user_id=user.id, action="auth.login_succeeded", resource_type="refresh_session",
        resource_id=session.id, ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"), metadata_={},
    ))
    await db.commit()
    _set_refresh_cookie(response, refresh_token)

    # Suppress Celery audit logging in test/development (Celery tries to connect to Redis and blocks)
    if __import__("os").environ.get("CELERY_TASK_ALWAYS_EAGER") != "1":
        try:
            log_audit.delay(str(user.id), "login", "user", str(user.id), ip_address=request.client.host)
        except Exception:
            pass  # Celery not available in test/development environments

    return TokenResponse(
        access_token=access_token,
        password_change_required=user.must_change_password,
        account_email=user.email if user.must_change_password else None,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    refresh_token = request.cookies.get("refresh_token")
    payload = decode_access_token(refresh_token) if refresh_token else None
    if not payload or payload.get("type") != "refresh":
        return _refresh_unauthorized("Invalid refresh token")

    user_id = payload.get("sub")
    session_id = payload.get("sid")
    if not user_id or not session_id:
        return _refresh_unauthorized("Invalid refresh token")
    try:
        parsed_session_id = uuid.UUID(session_id)
        parsed_user_id = uuid.UUID(user_id)
    except (TypeError, ValueError):
        return _refresh_unauthorized("Invalid refresh token")
    session_result = await db.execute(refresh_session_for_update_query(parsed_session_id))
    session = session_result.scalar_one_or_none()
    if not session or session.user_id != parsed_user_id or session.token_hash != _token_hash(refresh_token):
        return _refresh_unauthorized("Invalid refresh token")
    if session.replaced_by_id is not None:
        if session.reuse_detected_at is None:
            session.reuse_detected_at = utcnow()
            await revoke_user_sessions(db, session.user_id)
            db.add(AuditEntry(
                user_id=session.user_id, action="auth.refresh_reuse_detected", resource_type="refresh_session",
                resource_id=session.id, ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"), metadata_={},
            ))
            await db.commit()
        return _refresh_unauthorized("Refresh token reuse detected")
    if session.revoked_at is not None:
        return _refresh_unauthorized("Invalid refresh token")
    if session_is_expired(session):
        session.revoked_at = utcnow()
        await db.commit()
        return _refresh_unauthorized("Refresh token expired")

    result = await db.execute(select(User).where(User.id == parsed_user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        session.revoked_at = utcnow()
        await db.commit()
        return _refresh_unauthorized("User not found or inactive")

    new_refresh_token, replacement = await _issue_session(db, user)
    access_token = create_access_token(data={"sub": str(user.id), "sid": str(replacement.id)})
    session.last_used_at = utcnow()
    session.revoked_at = session.last_used_at
    session.replaced_by_id = replacement.id
    await db.commit()
    _set_refresh_cookie(response, new_refresh_token)

    return TokenResponse(
        access_token=access_token,
        password_change_required=user.must_change_password,
        account_email=user.email if user.must_change_password else None,
    )


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    data: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Current password is incorrect")
    if verify_password(data.new_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "New password must be different")
    user.password_hash = hash_password(data.new_password)
    user.must_change_password = False
    await revoke_user_sessions(db, user.id)
    db.add(AuditEntry(user_id=user.id, action="user.password_changed", resource_type="user", resource_id=user.id, metadata_={}))
    await db.commit()


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_active_user), db: AsyncSession = Depends(get_db)):
    role_slugs = sorted(await rbac.effective_role_slugs(db, user))
    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
        roles=[rbac.role_name_for_slug(slug) for slug in role_slugs],
        role_slugs=role_slugs,
        permissions=sorted(await rbac.effective_permissions(db, user)),
    )


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    token = request.cookies.get("refresh_token")
    payload = decode_access_token(token) if token else None
    if payload and payload.get("sid") and payload.get("sub"):
        try:
            session_id = uuid.UUID(payload["sid"])
            user_id = uuid.UUID(payload["sub"])
        except (TypeError, ValueError):
            session_id = user_id = None
        result = await db.execute(refresh_session_for_update_query(session_id)) if session_id else None
        session = result.scalar_one_or_none() if result else None
        if session and session.user_id == user_id and session.revoked_at is None:
            session.revoked_at = utcnow()
            db.add(AuditEntry(user_id=user_id, action="auth.logout", resource_type="refresh_session", resource_id=session.id, metadata_={}))
            await db.commit()
    _delete_refresh_cookie(response)
    return {"message": "Logged out successfully"}
