"""Metadata field and value API endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, field_validator
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user, is_records_administrator
from app.models import User, Workspace, MetadataField, MetadataValue, FileRecord, Folder
from app.services.permissions import require_permission
from app.services.metadata import validate_metadata_value
from app.tasks.files import task_index_file

router = APIRouter(prefix="/metadata", tags=["metadata"])


class CreateMetadataField(BaseModel):
    name: str
    field_type: str
    is_required: bool = False
    workspace_id: uuid.UUID | None = None
    validation_rules: dict | None = None

    @field_validator("field_type")
    @classmethod
    def validate_field_type(cls, v: str) -> str:
        allowed = {"text", "date", "select", "number", "bool"}
        if v not in allowed:
            raise ValueError(f"field_type must be one of {allowed}")
        return v


class UpdateMetadataField(BaseModel):
    name: str | None = None
    is_required: bool | None = None
    validation_rules: dict | None = None


class MetadataFieldResponse(BaseModel):
    id: str
    name: str
    field_type: str
    is_required: bool
    workspace_id: str | None
    validation_rules: dict | None
    created_at: str

    model_config = {"from_attributes": True}


class SetMetadataValue(BaseModel):
    file_id: uuid.UUID
    field_id: uuid.UUID
    value: dict | str | int | bool | None = None


class MetadataValueResponse(BaseModel):
    id: str
    file_id: str
    field_id: str
    value: dict | str | int | bool | None

    model_config = {"from_attributes": True}


# ── Metadata Field CRUD ────────────────────────────────────────────────────────

@router.get("", response_model=list[MetadataFieldResponse])
async def list_metadata_fields(
    workspace_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all metadata field definitions, optionally filtered by workspace."""
    query = select(MetadataField)
    if workspace_id is not None:
        await require_permission(db, user, "workspace", workspace_id, "viewer")
        query = query.where(
            or_(
                MetadataField.workspace_id == workspace_id,
                MetadataField.workspace_id.is_(None),  # global fields
            )
        )
    else:
        query = query.where(MetadataField.workspace_id.is_(None))
    result = await db.execute(query)
    fields = result.scalars().all()
    return [
        MetadataFieldResponse(
            id=str(f.id),
            name=f.name,
            field_type=f.field_type,
            is_required=f.is_required,
            workspace_id=str(f.workspace_id) if f.workspace_id else None,
            validation_rules=f.validation_rules,
            created_at=f.created_at.isoformat(),
        )
        for f in fields
    ]


@router.post("", response_model=MetadataFieldResponse, status_code=status.HTTP_201_CREATED)
async def create_metadata_field(
    data: CreateMetadataField,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create a new metadata field definition."""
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
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admin can create global metadata fields")
    field = MetadataField(
        name=data.name,
        field_type=data.field_type,
        is_required=data.is_required,
        workspace_id=data.workspace_id,
        validation_rules=data.validation_rules,
    )
    db.add(field)
    await db.commit()
    await db.refresh(field)
    return MetadataFieldResponse(
        id=str(field.id),
        name=field.name,
        field_type=field.field_type,
        is_required=field.is_required,
        workspace_id=str(field.workspace_id) if field.workspace_id else None,
        validation_rules=field.validation_rules,
        created_at=field.created_at.isoformat(),
    )


@router.get("/{field_id}", response_model=MetadataFieldResponse)
async def get_metadata_field(
    field_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Get a metadata field definition."""
    result = await db.execute(select(MetadataField).where(MetadataField.id == field_id))
    field = result.scalar_one_or_none()
    if not field:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Metadata field not found")
    if field.workspace_id:
        await require_permission(db, user, "workspace", field.workspace_id, "viewer")
    return MetadataFieldResponse(
        id=str(field.id),
        name=field.name,
        field_type=field.field_type,
        is_required=field.is_required,
        workspace_id=str(field.workspace_id) if field.workspace_id else None,
        validation_rules=field.validation_rules,
        created_at=field.created_at.isoformat(),
    )


@router.patch("/{field_id}", response_model=MetadataFieldResponse)
async def update_metadata_field(
    field_id: uuid.UUID,
    data: UpdateMetadataField,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Update a metadata field definition."""
    result = await db.execute(select(MetadataField).where(MetadataField.id == field_id))
    field = result.scalar_one_or_none()
    if not field:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Metadata field not found")
    if field.workspace_id:
        await require_permission(db, user, "workspace", field.workspace_id, "manager")
    elif not await is_records_administrator(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admin can update global metadata fields")
    if data.name is not None:
        field.name = data.name
    if data.is_required is not None:
        field.is_required = data.is_required
    if data.validation_rules is not None:
        field.validation_rules = data.validation_rules
    await db.commit()
    await db.refresh(field)
    return MetadataFieldResponse(
        id=str(field.id),
        name=field.name,
        field_type=field.field_type,
        is_required=field.is_required,
        workspace_id=str(field.workspace_id) if field.workspace_id else None,
        validation_rules=field.validation_rules,
        created_at=field.created_at.isoformat(),
    )


@router.delete("/{field_id}")
async def delete_metadata_field(
    field_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Delete a metadata field definition (cascades to values)."""
    result = await db.execute(select(MetadataField).where(MetadataField.id == field_id))
    field = result.scalar_one_or_none()
    if not field:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Metadata field not found")
    if field.workspace_id:
        await require_permission(db, user, "workspace", field.workspace_id, "manager")
    elif not await is_records_administrator(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admin can delete global metadata fields")
    # Delete associated values first
    values_result = await db.execute(
        select(MetadataValue).where(MetadataValue.field_id == field_id)
    )
    for v in values_result.scalars().all():
        await db.delete(v)
    await db.delete(field)
    await db.commit()
    return {"message": "Metadata field deleted"}


# ── Per-file metadata values ────────────────────────────────────────────────────

@router.get("/files/{file_id}", response_model=list[MetadataValueResponse])
async def get_file_metadata(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Get all metadata values for a file."""
    await require_permission(db, user, "file", file_id, "viewer")
    result = await db.execute(
        select(MetadataValue).where(MetadataValue.file_id == file_id)
    )
    values = result.scalars().all()
    return [
        MetadataValueResponse(
            id=str(v.id),
            file_id=str(v.file_id),
            field_id=str(v.field_id),
            value=v.value,
        )
        for v in values
    ]


@router.post("/values", response_model=MetadataValueResponse, status_code=status.HTTP_201_CREATED)
async def set_metadata_value(
    data: SetMetadataValue,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Set a metadata value for a file-field pair (upsert)."""
    # Verify file exists
    file_result = await db.execute(
        select(FileRecord).where(
            and_(FileRecord.id == data.file_id, FileRecord.is_deleted == False)  # noqa: E712
        )
    )
    file_record = file_result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    await require_permission(db, user, "file", data.file_id, "editor")
    # Verify field exists
    field_result = await db.execute(
        select(MetadataField).where(MetadataField.id == data.field_id)
    )
    field = field_result.scalar_one_or_none()
    if not field:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Metadata field not found")
    folder_result = await db.execute(select(Folder).where(Folder.id == file_record.folder_id))
    folder = folder_result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")
    if field.workspace_id is not None and field.workspace_id != folder.workspace_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Metadata field does not apply to this file")
    validate_metadata_value(field, data.value)
    # Upsert
    existing_result = await db.execute(
        select(MetadataValue).where(
            and_(
                MetadataValue.file_id == data.file_id,
                MetadataValue.field_id == data.field_id,
            )
        )
    )
    existing = existing_result.scalar_one_or_none()
    if existing:
        existing.value = data.value
        await db.commit()
        await db.refresh(existing)
        if file_record.current_version_id:
            try:
                task_index_file.delay(str(file_record.current_version_id))
            except Exception:
                pass
        return MetadataValueResponse(
            id=str(existing.id),
            file_id=str(existing.file_id),
            field_id=str(existing.field_id),
            value=existing.value,
        )
    mv = MetadataValue(file_id=data.file_id, field_id=data.field_id, value=data.value)
    db.add(mv)
    await db.commit()
    await db.refresh(mv)
    if file_record.current_version_id:
        try:
            task_index_file.delay(str(file_record.current_version_id))
        except Exception:
            pass
    return MetadataValueResponse(
        id=str(mv.id),
        file_id=str(mv.file_id),
        field_id=str(mv.field_id),
        value=mv.value,
    )


@router.delete("/values/{value_id}")
async def delete_metadata_value(
    value_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Delete a single metadata value."""
    result = await db.execute(select(MetadataValue).where(MetadataValue.id == value_id))
    value = result.scalar_one_or_none()
    if not value:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Metadata value not found")
    await require_permission(db, user, "file", value.file_id, "editor")
    file_id = value.file_id
    await db.delete(value)
    await db.commit()
    file_result = await db.execute(select(FileRecord).where(FileRecord.id == file_id))
    file_record = file_result.scalar_one_or_none()
    if file_record and file_record.current_version_id:
        try:
            task_index_file.delay(str(file_record.current_version_id))
        except Exception:
            pass
    return {"message": "Metadata value deleted"}
