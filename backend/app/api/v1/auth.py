"""Auth endpoints — register, login, refresh, logout, me."""

import uuid
from typing import Annotated
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.core import hash_password, verify_password, create_access_token, create_refresh_token, decode_access_token
from app.models import User
from app.services import rbac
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
    refresh_token: str
    token_type: str = "bearer"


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


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == data.email))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    hashed = hash_password(data.password)
    user = User(
        email=data.email,
        password_hash=hashed,
        display_name=data.display_name or data.email.split("@")[0],
        role="editor",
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
    body: Annotated[LoginRequest | None, Body()] = None,
    email: Annotated[EmailStr | None, Query()] = None,
    password: Annotated[str | None, Query()] = None,
    db: AsyncSession = Depends(get_db),
):
    credentials = body or (LoginRequest(email=email, password=password) if email and password else None)
    if credentials is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Email and password are required")

    result = await db.execute(select(User).where(User.email == credentials.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})

    # Suppress Celery audit logging in test/development (Celery tries to connect to Redis and blocks)
    if __import__("os").environ.get("CELERY_TASK_ALWAYS_EAGER") != "1":
        try:
            log_audit.delay(str(user.id), "login", "user", str(user.id), ip_address=request.client.host)
        except Exception:
            pass  # Celery not available in test/development environments

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(data: RefreshRequest, db: AsyncSession = Depends(get_db)):
    payload = decode_access_token(data.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")

    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")

    access_token = create_access_token(data={"sub": str(user.id)})
    new_refresh_token = create_refresh_token(data={"sub": str(user.id)})

    return TokenResponse(access_token=access_token, refresh_token=new_refresh_token)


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
async def logout(user: User = Depends(get_current_active_user)):
    return {"message": "Logged out successfully"}
