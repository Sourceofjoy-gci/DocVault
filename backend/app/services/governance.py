"""Shared fail-closed governance invariants for protected file state."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models


async def has_active_legal_hold(db: AsyncSession, file_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(models.LegalHold.id)
        .where(
            models.LegalHold.file_id == file_id,
            models.LegalHold.released_at.is_(None),
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def is_quarantine_managed(db: AsyncSession, file_record) -> bool:
    if getattr(file_record, "lifecycle_state", None) == "quarantined":
        return True
    if not file_record.current_version_id:
        return False
    result = await db.execute(
        select(models.FileVersion.virus_scan_status).where(
            models.FileVersion.id == file_record.current_version_id
        )
    )
    return result.scalar_one_or_none() in {"quarantined", "infected"}


async def file_workspace_id(db: AsyncSession, file_record) -> uuid.UUID:
    result = await db.execute(
        select(models.Folder.workspace_id).where(models.Folder.id == file_record.folder_id)
    )
    workspace_id = result.scalar_one_or_none()
    if workspace_id is None:
        raise ValueError("File folder does not resolve to a workspace")
    return workspace_id
