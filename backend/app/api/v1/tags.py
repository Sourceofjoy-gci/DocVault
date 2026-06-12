"""Tag API endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, get_current_active_user
from app.models import User, Tag, FileRecord
from app.services.permissions import require_permission
from app.tasks.files import task_index_file

router = APIRouter(prefix="/tags", tags=["tags"])


class TagResponse(BaseModel):
    id: str
    name: str
    created_at: str

    model_config = {"from_attributes": True}


class AddTagToFileRequest(BaseModel):
    file_id: uuid.UUID
    tag_name: str


# ── Tag CRUD ────────────────────────────────────────────────────────────────────

@router.get("", response_model=list[TagResponse])
async def list_tags(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all tags."""
    result = await db.execute(select(Tag).order_by(Tag.name))
    tags = result.scalars().all()
    return [
        TagResponse(
            id=str(t.id),
            name=t.name,
            created_at=t.created_at.isoformat(),
        )
        for t in tags
    ]


@router.post("", response_model=TagResponse, status_code=status.HTTP_201_CREATED)
async def create_tag(
    name: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create a new tag (or return existing tag with same name)."""
    existing_result = await db.execute(select(Tag).where(Tag.name == name))
    existing = existing_result.scalar_one_or_none()
    if existing:
        return TagResponse(
            id=str(existing.id),
            name=existing.name,
            created_at=existing.created_at.isoformat(),
        )
    tag = Tag(name=name)
    db.add(tag)
    await db.commit()
    await db.refresh(tag)
    return TagResponse(
        id=str(tag.id),
        name=tag.name,
        created_at=tag.created_at.isoformat(),
    )


@router.delete("/{tag_id}")
async def delete_tag(
    tag_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Delete a tag."""
    result = await db.execute(select(Tag).where(Tag.id == tag_id))
    tag = result.scalar_one_or_none()
    if not tag:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tag not found")
    await db.delete(tag)
    await db.commit()
    return {"message": "Tag deleted"}


# ── File tagging ────────────────────────────────────────────────────────────────

@router.post("/files/{file_id}", response_model=list[TagResponse])
async def add_tag_to_file(
    file_id: uuid.UUID,
    data: AddTagToFileRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Add a tag to a file by name (creates tag if needed)."""
    # Verify file exists
    file_result = await db.execute(
        select(FileRecord).options(selectinload(FileRecord.tags)).where(
            and_(FileRecord.id == file_id, FileRecord.is_deleted == False)  # noqa: E712
        )
    )
    file_record = file_result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    await require_permission(db, user, "file", file_record.id, "editor")

    # Get or create tag
    tag_result = await db.execute(select(Tag).where(Tag.name == data.tag_name))
    tag = tag_result.scalar_one_or_none()
    if not tag:
        tag = Tag(name=data.tag_name)
        db.add(tag)
        await db.flush()

    # Add to file if not already present
    if tag not in file_record.tags:
        file_record.tags.append(tag)
        await db.commit()
        if file_record.current_version_id:
            try:
                task_index_file.delay(str(file_record.current_version_id))
            except Exception:
                pass

    # Reload to get fresh list
    await db.refresh(file_record, attribute_names=["tags"])
    return [
        TagResponse(id=str(t.id), name=t.name, created_at=t.created_at.isoformat())
        for t in file_record.tags
    ]


@router.delete("/files/{file_id}/{tag_id}")
async def remove_tag_from_file(
    file_id: uuid.UUID,
    tag_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Remove a tag from a file."""
    file_result = await db.execute(
        select(FileRecord).options(selectinload(FileRecord.tags)).where(
            and_(FileRecord.id == file_id, FileRecord.is_deleted == False)  # noqa: E712
        )
    )
    file_record = file_result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    await require_permission(db, user, "file", file_record.id, "editor")
    tag_result = await db.execute(select(Tag).where(Tag.id == tag_id))
    tag = tag_result.scalar_one_or_none()
    if not tag:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tag not found")
    if tag in file_record.tags:
        file_record.tags.remove(tag)
        await db.commit()
        if file_record.current_version_id:
            try:
                task_index_file.delay(str(file_record.current_version_id))
            except Exception:
                pass
    return {"message": "Tag removed from file"}


@router.get("/files/{file_id}", response_model=list[TagResponse])
async def list_file_tags(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all tags on a file."""
    file_result = await db.execute(
        select(FileRecord).options(selectinload(FileRecord.tags)).where(
            and_(FileRecord.id == file_id, FileRecord.is_deleted == False)  # noqa: E712
        )
    )
    file_record = file_result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    await require_permission(db, user, "file", file_record.id, "viewer")
    await db.refresh(file_record, attribute_names=["tags"])
    return [
        TagResponse(id=str(t.id), name=t.name, created_at=t.created_at.isoformat())
        for t in file_record.tags
    ]
