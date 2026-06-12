"""User management endpoints."""

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user, require_role
from app.models import User

router = APIRouter(prefix="/users", tags=["users"])


class UserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    is_active: bool

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    display_name: str | None = None


class UserListResponse(BaseModel):
    users: list[UserResponse]
    total: int


class AdminUserSummary(BaseModel):
    total: int
    active: int
    inactive: int
    admins: int
    editors: int
    viewers: int


@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_active_user)):
    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.patch("/me", response_model=UserResponse)
async def update_me(data: UserUpdate, user: User = Depends(get_current_active_user), db: AsyncSession = Depends(get_db)):
    if data.display_name is not None:
        user.display_name = data.display_name
    await db.commit()
    await db.refresh(user)
    return UserResponse(
        id=str(user.id),
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.get("", response_model=UserListResponse)
async def list_users(
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User))
    users = result.scalars().all()
    return UserListResponse(
        users=[
            UserResponse(
                id=str(u.id),
                email=u.email,
                display_name=u.display_name,
                role=u.role,
                is_active=u.is_active,
            )
            for u in users
        ],
        total=len(users),
    )


@router.get("/search", response_model=UserListResponse)
async def search_users(
    q: str = Query("", max_length=120),
    limit: int = Query(20, ge=1, le=50),
    user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Search active users for share dialogs without exposing admin-only user management."""
    term = q.strip()
    query = select(User).where(User.is_active == True)  # noqa: E712
    if term:
        pattern = f"%{term}%"
        query = query.where(
            or_(
                User.email.ilike(pattern),
                User.display_name.ilike(pattern),
            )
        )
    query = query.where(User.id != user.id).order_by(User.display_name, User.email).limit(limit)
    result = await db.execute(query)
    users = result.scalars().all()
    return UserListResponse(
        users=[
            UserResponse(
                id=str(u.id),
                email=u.email,
                display_name=u.display_name,
                role=u.role,
                is_active=u.is_active,
            )
            for u in users
        ],
        total=len(users),
    )


@router.get("/admin-summary", response_model=AdminUserSummary)
async def admin_summary(
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User))
    users = result.scalars().all()
    return AdminUserSummary(
        total=len(users),
        active=sum(1 for item in users if item.is_active),
        inactive=sum(1 for item in users if not item.is_active),
        admins=sum(1 for item in users if item.role == "admin"),
        editors=sum(1 for item in users if item.role == "editor"),
        viewers=sum(1 for item in users if item.role == "viewer"),
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UUID,
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    target.is_active = False
    await db.commit()
