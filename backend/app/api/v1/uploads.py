"""Resumable upload session endpoints."""

import io
import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.api.v1.files import BLOCKED_MIME_TYPES, MAX_FILE_SIZE, compute_sha256
from app.core.storage import get_bucket, get_minio_client
from app.models import FileRecord, FileVersion, Folder, MetadataValue, UploadSession, User
from app.services.metadata import validate_metadata_payload
from app.services.permissions import require_permission
from app.services.storage_quota import ensure_storage_quota
from app.tasks.files import task_index_file, task_virus_scan

router = APIRouter(prefix="/uploads", tags=["uploads"])
logger = logging.getLogger(__name__)


class CreateUploadSession(BaseModel):
    file_name: str
    mime_type: str = "application/octet-stream"
    size_bytes: int = Field(gt=0)
    folder_id: uuid.UUID
    total_chunks: int = Field(gt=0, le=1000)
    chunk_size: int = Field(gt=0, le=MAX_FILE_SIZE)
    metadata_values: dict[str, object] | None = None

    @field_validator("file_name")
    @classmethod
    def validate_file_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("File name cannot be empty")
        return name

    @model_validator(mode="after")
    def validate_geometry(self):
        minimum_size = (self.total_chunks - 1) * self.chunk_size + 1
        maximum_size = self.total_chunks * self.chunk_size
        if not minimum_size <= self.size_bytes <= maximum_size:
            raise ValueError("Declared size is inconsistent with chunk geometry")
        return self


class UploadSessionResponse(BaseModel):
    id: str
    file_name: str
    mime_type: str
    size_bytes: int
    folder_id: str
    created_by_id: str
    total_chunks: int
    chunk_size: int
    uploaded_chunks: list[int]
    status: str
    created_at: str
    updated_at: str
    completed_at: str | None


class FileResponse(BaseModel):
    id: str
    name: str
    size_bytes: int
    mime_type: str
    folder_id: str
    uploaded_by: str
    current_version_id: str | None


class CompleteUploadResponse(BaseModel):
    session: UploadSessionResponse
    file: FileResponse


def session_response(session: UploadSession) -> UploadSessionResponse:
    return UploadSessionResponse(
        id=str(session.id),
        file_name=session.file_name,
        mime_type=session.mime_type,
        size_bytes=session.size_bytes,
        folder_id=str(session.folder_id),
        created_by_id=str(session.created_by_id),
        total_chunks=session.total_chunks,
        chunk_size=session.chunk_size,
        uploaded_chunks=sorted(session.uploaded_chunks or []),
        status=session.status,
        created_at=session.created_at.isoformat(),
        updated_at=session.updated_at.isoformat(),
        completed_at=session.completed_at.isoformat() if session.completed_at else None,
    )


def file_response(file_record: FileRecord) -> FileResponse:
    return FileResponse(
        id=str(file_record.id),
        name=file_record.name,
        size_bytes=file_record.size_bytes,
        mime_type=file_record.mime_type,
        folder_id=str(file_record.folder_id),
        uploaded_by=str(file_record.uploaded_by),
        current_version_id=str(file_record.current_version_id) if file_record.current_version_id else None,
    )


async def get_session_or_404(db: AsyncSession, session_id: uuid.UUID, *, for_update: bool = False) -> UploadSession:
    query = select(UploadSession).where(UploadSession.id == session_id)
    if for_update:
        query = query.with_for_update()
    result = await db.execute(query)
    upload_session = result.scalar_one_or_none()
    if not upload_session:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload session not found")
    return upload_session


async def get_folder_or_404(db: AsyncSession, folder_id: uuid.UUID) -> Folder:
    result = await db.execute(
        select(Folder).where(
            and_(
                Folder.id == folder_id,
                Folder.is_deleted == False,  # noqa: E712
            )
        )
    )
    folder = result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")
    return folder


async def require_session_owner_or_folder_contributor(
    db: AsyncSession,
    user: User,
    upload_session: UploadSession,
) -> None:
    if upload_session.created_by_id == user.id:
        return
    await require_permission(db, user, "folder", upload_session.folder_id, "contributor")


def chunk_key(session_id: uuid.UUID, index: int) -> str:
    return f"uploads/{session_id}/{index}"


def read_storage_object(obj) -> bytes:
    body = obj.get("Body") if isinstance(obj, dict) else obj
    try:
        return body.read()
    finally:
        close = getattr(body, "close", None)
        if close:
            close()


@router.post("/sessions", response_model=UploadSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_upload_session(
    data: CreateUploadSession,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create a resumable upload session."""
    if data.size_bytes > MAX_FILE_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {MAX_FILE_SIZE} bytes")
    if data.mime_type in BLOCKED_MIME_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "File type is blocked")

    folder = await get_folder_or_404(db, data.folder_id)
    await require_permission(db, user, "folder", folder.id, "contributor")
    metadata_values = data.metadata_values or {}
    await validate_metadata_payload(db, folder.workspace_id, metadata_values)
    await ensure_storage_quota(db, folder.workspace_id, data.size_bytes)

    upload_session = UploadSession(
        file_name=data.file_name,
        mime_type=data.mime_type,
        size_bytes=data.size_bytes,
        folder_id=data.folder_id,
        created_by_id=user.id,
        total_chunks=data.total_chunks,
        chunk_size=data.chunk_size,
        uploaded_chunks=[],
        metadata_values=metadata_values,
        status="active",
    )
    db.add(upload_session)
    await db.commit()
    await db.refresh(upload_session)
    return session_response(upload_session)


@router.get("/sessions/{session_id}", response_model=UploadSessionResponse)
async def get_upload_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Return resumable upload session state."""
    upload_session = await get_session_or_404(db, session_id)
    await require_session_owner_or_folder_contributor(db, user, upload_session)
    return session_response(upload_session)


@router.post("/sessions/{session_id}/chunks/{chunk_index}", response_model=UploadSessionResponse)
async def upload_chunk(
    session_id: uuid.UUID,
    chunk_index: int,
    chunk: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Upload or replace one chunk in a resumable upload session."""
    upload_session = await get_session_or_404(db, session_id, for_update=True)
    await require_session_owner_or_folder_contributor(db, user, upload_session)
    if upload_session.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Upload session is not active")

    if chunk_index < 0 or chunk_index >= upload_session.total_chunks:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Chunk index is outside the upload session range")

    contents = await chunk.read()
    expected_size = (
        upload_session.chunk_size
        if chunk_index < upload_session.total_chunks - 1
        else upload_session.size_bytes - ((upload_session.total_chunks - 1) * upload_session.chunk_size)
    )
    if len(contents) != expected_size:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Chunk size does not match upload geometry")

    client = get_minio_client()
    client.put_object(
        Bucket=get_bucket(),
        Key=chunk_key(upload_session.id, chunk_index),
        Body=io.BytesIO(contents),
        ContentLength=len(contents),
        ContentType="application/octet-stream",
    )

    uploaded_chunks = set(upload_session.uploaded_chunks or [])
    uploaded_chunks.add(chunk_index)
    upload_session.uploaded_chunks = sorted(uploaded_chunks)
    await db.commit()
    await db.refresh(upload_session)
    return session_response(upload_session)


@router.post("/sessions/{session_id}/complete", response_model=CompleteUploadResponse, status_code=status.HTTP_201_CREATED)
async def complete_upload_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Assemble uploaded chunks into a normal file record and version."""
    upload_session = await get_session_or_404(db, session_id, for_update=True)
    await require_session_owner_or_folder_contributor(db, user, upload_session)
    if upload_session.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Upload session is not active")

    required = set(range(upload_session.total_chunks))
    uploaded = set(upload_session.uploaded_chunks or [])
    missing = sorted(required - uploaded)
    if missing:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Upload session is missing chunks: {missing}")

    client = get_minio_client()
    bucket = get_bucket()
    assembled = bytearray()
    for index in range(upload_session.total_chunks):
        obj = client.get_object(Bucket=bucket, Key=chunk_key(upload_session.id, index))
        assembled.extend(read_storage_object(obj))

    contents = bytes(assembled)
    if len(contents) != upload_session.size_bytes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Assembled upload size does not match the session")

    file_hash = compute_sha256(contents)
    file_record = FileRecord(
        name=upload_session.file_name,
        mime_type=upload_session.mime_type,
        size_bytes=upload_session.size_bytes,
        hash_sha256=file_hash,
        folder_id=upload_session.folder_id,
        uploaded_by=user.id,
    )
    db.add(file_record)
    await db.flush()

    version = FileVersion(
        file_id=file_record.id,
        version_number=1,
        storage_key=f"{file_record.id}/1",
        size_bytes=upload_session.size_bytes,
        hash_sha256=file_hash,
        created_by_id=user.id,
        virus_scan_status="pending",
    )
    db.add(version)
    await db.flush()
    file_record.current_version_id = version.id

    for field_id, value in (upload_session.metadata_values or {}).items():
        db.add(MetadataValue(file_id=file_record.id, field_id=uuid.UUID(field_id), value=value))

    client.put_object(
        Bucket=bucket,
        Key=version.storage_key,
        Body=io.BytesIO(contents),
        ContentLength=len(contents),
        ContentType=upload_session.mime_type,
    )
    for index in range(upload_session.total_chunks):
        delete_object = getattr(client, "delete_object", None)
        if delete_object:
            delete_object(Bucket=bucket, Key=chunk_key(upload_session.id, index))

    upload_session.status = "completed"
    upload_session.completed_at = datetime.utcnow()
    await db.commit()
    await db.refresh(upload_session)
    await db.refresh(file_record)
    try:
        task_virus_scan.delay(str(version.id))
    except Exception:
        logger.exception("Failed to queue mandatory malware scan for file_version_id=%s", version.id)
    try:
        task_index_file.delay(str(version.id))
    except Exception:
        logger.exception("Failed to queue indexing for file_version_id=%s", version.id)

    return CompleteUploadResponse(
        session=session_response(upload_session),
        file=file_response(file_record),
    )
