"""API token management endpoints."""

import datetime
import hashlib
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, get_db
from app.core.api_token_scopes import scopes_cover, validate_api_token_scopes
import app.models as models

router = APIRouter(prefix="/api-tokens", tags=["api-tokens"])


class ApiTokenCreate(BaseModel):
    name: str
    scopes: list[str] = []
    expires_at: datetime.datetime | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Token name is required")
        return value[:120]

    @field_validator("scopes")
    @classmethod
    def validate_scopes(cls, value: list[str]) -> list[str]:
        return validate_api_token_scopes(value)


class ApiTokenResponse(BaseModel):
    id: str
    name: str
    token_prefix: str
    scopes: list[str]
    created_at: str
    last_used_at: str | None
    expires_at: str | None
    revoked_at: str | None


class ApiTokenCreateResponse(ApiTokenResponse):
    token: str


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def token_response(token) -> ApiTokenResponse:
    return ApiTokenResponse(
        id=str(token.id),
        name=token.name,
        token_prefix=token.token_prefix,
        scopes=list(token.scopes or []),
        created_at=token.created_at.isoformat(),
        last_used_at=token.last_used_at.isoformat() if token.last_used_at else None,
        expires_at=token.expires_at.isoformat() if token.expires_at else None,
        revoked_at=token.revoked_at.isoformat() if token.revoked_at else None,
    )


def ensure_token_scope(request: Request, scope: str) -> None:
    if getattr(request.state, "auth_method", "jwt") != "api_token":
        return
    scopes = set(getattr(request.state, "api_token_scopes", []) or [])
    if "*" not in scopes and scope not in scopes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "API token scope is not sufficient")


@router.post("", response_model=ApiTokenCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_token(
    data: ApiTokenCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    if getattr(request.state, "auth_method", "jwt") == "api_token":
        parent_scopes = list(getattr(request.state, "api_token_scopes", []) or [])
        if not scopes_cover(parent_scopes, data.scopes):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Child API token scopes must be a subset of the parent token",
            )
        parent_expiry = getattr(request.state, "api_token_expires_at", None)
        if parent_expiry and (
            data.expires_at is None or data.expires_at > parent_expiry
        ):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Child API token cannot outlive the parent token",
            )
    raw_token = f"dv_{secrets.token_urlsafe(32)}"
    token_hash = hash_token(raw_token)
    token = models.ApiToken(
        user_id=user.id,
        name=data.name,
        token_hash=token_hash,
        token_prefix=raw_token[:12],
        scopes=data.scopes,
        expires_at=data.expires_at,
    )
    db.add(token)
    await db.commit()
    await db.refresh(token)
    response = token_response(token).model_dump()
    response["token"] = raw_token
    return ApiTokenCreateResponse(**response)


@router.get("", response_model=list[ApiTokenResponse])
async def list_tokens(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    ensure_token_scope(request, "tokens:read")
    result = await db.execute(select(models.ApiToken).where(models.ApiToken.user_id == user.id).order_by(models.ApiToken.created_at.desc()))
    return [token_response(token) for token in result.scalars().all()]


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_token(
    token_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    ensure_token_scope(request, "tokens:write")
    result = await db.execute(
        select(models.ApiToken).where(models.ApiToken.id == token_id, models.ApiToken.user_id == user.id)
    )
    token = result.scalar_one_or_none()
    if not token:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API token not found")
    token.revoked_at = datetime.datetime.utcnow()
    await db.commit()
    return None
