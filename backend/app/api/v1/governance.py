"""Retention category and legal hold API endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user, is_records_administrator
from app.models import User, Workspace, RetentionCategory, LegalHold, FileRecord
from app.services.permissions import can_access, require_permission

router = APIRouter(prefix="/governance", tags=["governance"])


# ── Retention Categories ────────────────────────────────────────────────────────

class RetentionCategoryResponse(BaseModel):
    id: str
    name: str
    retention_days: int
    disposal_action: str
    workspace_id: str | None
    created_at: str

    model_config = {"from_attributes": True}


class CreateRetentionCategory(BaseModel):
    name: str
    retention_days: int
    disposal_action: str
    workspace_id: uuid.UUID | None = None

    @field_validator("disposal_action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        allowed = {"archive", "delete", "review"}
        if v not in allowed:
            raise ValueError(f"disposal_action must be one of {allowed}")
        return v


class UpdateRetentionCategory(BaseModel):
    name: str | None = None
    retention_days: int | None = None
    disposal_action: str | None = None

    @field_validator("disposal_action")
    @classmethod
    def validate_action(cls, v: str | None) -> str | None:
        if v is None:
            return v
        allowed = {"archive", "delete", "review"}
        if v not in allowed:
            raise ValueError(f"disposal_action must be one of {allowed}")
        return v


@router.get("/retention", response_model=list[RetentionCategoryResponse])
async def list_retention_categories(
    workspace_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List retention categories, optionally filtered by workspace."""
    query = select(RetentionCategory)
    if workspace_id is not None:
        await require_permission(db, user, "workspace", workspace_id, "viewer")
        query = query.where(
            RetentionCategory.workspace_id.is_(None)
            | (RetentionCategory.workspace_id == workspace_id)
        )
    else:
        query = query.where(RetentionCategory.workspace_id.is_(None))
    result = await db.execute(query.order_by(RetentionCategory.name))
    cats = result.scalars().all()
    return [
        RetentionCategoryResponse(
            id=str(c.id), name=c.name, retention_days=c.retention_days,
            disposal_action=c.disposal_action,
            workspace_id=str(c.workspace_id) if c.workspace_id else None,
            created_at=c.created_at.isoformat(),
        )
        for c in cats
    ]


@router.post("/retention", response_model=RetentionCategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_retention_category(
    data: CreateRetentionCategory,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create a retention category."""
    if data.workspace_id:
        ws_result = await db.execute(
            select(Workspace).where(
                and_(Workspace.id == data.workspace_id, Workspace.is_deleted == False)  # noqa: E712
            )
        )
        if not ws_result.scalar_one_or_none():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
        await require_permission(db, user, "workspace", data.workspace_id, "manager")
    elif not await is_records_administrator(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admin can create global retention categories")
    cat = RetentionCategory(
        name=data.name,
        retention_days=data.retention_days,
        disposal_action=data.disposal_action,
        workspace_id=data.workspace_id,
    )
    db.add(cat)
    await db.commit()
    await db.refresh(cat)
    return RetentionCategoryResponse(
        id=str(cat.id), name=cat.name, retention_days=cat.retention_days,
        disposal_action=cat.disposal_action,
        workspace_id=str(cat.workspace_id) if cat.workspace_id else None,
        created_at=cat.created_at.isoformat(),
    )


@router.patch("/retention/{category_id}", response_model=RetentionCategoryResponse)
async def update_retention_category(
    category_id: uuid.UUID,
    data: UpdateRetentionCategory,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Update a retention category."""
    result = await db.execute(select(RetentionCategory).where(RetentionCategory.id == category_id))
    cat = result.scalar_one_or_none()
    if not cat:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Retention category not found")
    if cat.workspace_id:
        await require_permission(db, user, "workspace", cat.workspace_id, "manager")
    elif not await is_records_administrator(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admin can update global retention categories")

    if data.name is not None:
        cat.name = data.name
    if data.retention_days is not None:
        cat.retention_days = data.retention_days
    if data.disposal_action is not None:
        cat.disposal_action = data.disposal_action

    await db.commit()
    await db.refresh(cat)
    return RetentionCategoryResponse(
        id=str(cat.id), name=cat.name, retention_days=cat.retention_days,
        disposal_action=cat.disposal_action,
        workspace_id=str(cat.workspace_id) if cat.workspace_id else None,
        created_at=cat.created_at.isoformat(),
    )


@router.delete("/retention/{category_id}")
async def delete_retention_category(
    category_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Delete a retention category."""
    result = await db.execute(select(RetentionCategory).where(RetentionCategory.id == category_id))
    cat = result.scalar_one_or_none()
    if not cat:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Retention category not found")
    if cat.workspace_id:
        await require_permission(db, user, "workspace", cat.workspace_id, "manager")
    elif not await is_records_administrator(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admin can delete global retention categories")
    await db.delete(cat)
    await db.commit()
    return {"message": "Retention category deleted"}


# ── Legal Holds ──────────────────────────────────────────────────────────────────

class LegalHoldResponse(BaseModel):
    id: str
    file_id: str
    reason: str
    placed_by_id: str
    placed_at: str
    released_at: str | None

    model_config = {"from_attributes": True}


class PlaceLegalHold(BaseModel):
    file_id: uuid.UUID
    reason: str


@router.get("/legal-holds", response_model=list[LegalHoldResponse])
async def list_legal_holds(
    file_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all active legal holds, optionally filtered by file."""
    query = select(LegalHold).where(LegalHold.released_at.is_(None))
    if file_id is not None:
        await require_permission(db, user, "file", file_id, "viewer")
        query = query.where(LegalHold.file_id == file_id)
    result = await db.execute(query.order_by(LegalHold.placed_at.desc()))
    holds = []
    records_admin = await is_records_administrator(db, user)
    for hold in result.scalars().all():
        if records_admin or await can_access(db, user, "file", hold.file_id, "viewer", include_deleted=True):
            holds.append(hold)
    return [
        LegalHoldResponse(
            id=str(h.id), file_id=str(h.file_id), reason=h.reason,
            placed_by_id=str(h.placed_by_id),
            placed_at=h.placed_at.isoformat(),
            released_at=h.released_at.isoformat() if h.released_at else None,
        )
        for h in holds
    ]


@router.post("/legal-holds", response_model=LegalHoldResponse, status_code=status.HTTP_201_CREATED)
async def place_legal_hold(
    data: PlaceLegalHold,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Place a file under legal hold (immutable — file cannot be deleted)."""
    file_result = await db.execute(
        select(FileRecord).where(
            and_(FileRecord.id == data.file_id, FileRecord.is_deleted == False)  # noqa: E712
        ).with_for_update()
    )
    if not file_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    await require_permission(db, user, "file", data.file_id, "manager")
    hold = LegalHold(
        file_id=data.file_id,
        reason=data.reason,
        placed_by_id=user.id,
    )
    db.add(hold)
    await db.commit()
    await db.refresh(hold)
    return LegalHoldResponse(
        id=str(hold.id), file_id=str(hold.file_id), reason=hold.reason,
        placed_by_id=str(hold.placed_by_id),
        placed_at=hold.placed_at.isoformat(),
        released_at=None,
    )


@router.delete("/legal-holds/{hold_id}")
async def release_legal_hold(
    hold_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Release a legal hold (set released_at timestamp)."""
    result = await db.execute(select(LegalHold).where(LegalHold.id == hold_id))
    hold = result.scalar_one_or_none()
    if not hold:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Legal hold not found")
    await require_permission(db, user, "file", hold.file_id, "manager", include_deleted=True)
    hold.released_at = datetime.utcnow()
    await db.commit()
    return {"message": "Legal hold released"}


@router.get("/files/{file_id}/legal-holds", response_model=list[LegalHoldResponse])
async def list_file_legal_holds(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all legal holds (active and released) for a file."""
    await require_permission(db, user, "file", file_id, "viewer", include_deleted=True)
    result = await db.execute(
        select(LegalHold).where(LegalHold.file_id == file_id).order_by(LegalHold.placed_at.desc())
    )
    holds = result.scalars().all()
    return [
        LegalHoldResponse(
            id=str(h.id), file_id=str(h.file_id), reason=h.reason,
            placed_by_id=str(h.placed_by_id),
            placed_at=h.placed_at.isoformat(),
            released_at=h.released_at.isoformat() if h.released_at else None,
        )
        for h in holds
    ]
