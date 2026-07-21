"""Tokenized upload request endpoints."""

import hashlib
import io
import logging
import secrets
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.api.v1.files import BLOCKED_MIME_TYPES, MAX_FILE_SIZE, compute_sha256
from app.core.storage import get_bucket, get_minio_client
from app.models import FileRecord, FileVersion, Folder, UploadRequest, User
from app.services.permissions import require_permission
from app.services.storage_quota import ensure_storage_quota
from app.tasks.files import task_index_file, task_virus_scan

router = APIRouter(prefix="/upload-requests", tags=["upload-requests"])
logger = logging.getLogger(__name__)


class CreateUploadRequest(BaseModel):
    folder_id: uuid.UUID
    title: str | None = None
    expires_at: datetime | None = None
    max_uses: int | None = Field(default=None, gt=0)


class UploadRequestResponse(BaseModel):
    id: str
    title: str | None
    folder_id: str
    created_by_id: str
    expires_at: str | None
    max_uses: int | None
    use_count: int
    is_active: bool
    created_at: str
    disabled_at: str | None
    token: str | None = None
    upload_url: str | None = None


class PublicUploadRequestResponse(BaseModel):
    title: str | None
    expires_at: str | None
    max_uses: int | None
    use_count: int
    is_active: bool


class AnonymousUploadResponse(BaseModel):
    id: str
    name: str
    size_bytes: int
    mime_type: str
    folder_id: str
    uploaded_by: str
    current_version_id: str | None


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def upload_url(token: str) -> str:
    return f"/upload-request/{token}"


def request_response(upload_request: UploadRequest, token: str | None = None) -> UploadRequestResponse:
    return UploadRequestResponse(
        id=str(upload_request.id),
        title=upload_request.title,
        folder_id=str(upload_request.folder_id),
        created_by_id=str(upload_request.created_by_id),
        expires_at=upload_request.expires_at.isoformat() if upload_request.expires_at else None,
        max_uses=upload_request.max_uses,
        use_count=upload_request.use_count,
        is_active=upload_request.is_active,
        created_at=upload_request.created_at.isoformat(),
        disabled_at=upload_request.disabled_at.isoformat() if upload_request.disabled_at else None,
        token=token,
        upload_url=upload_url(token) if token else None,
    )


def anonymous_upload_response(file_record: FileRecord) -> AnonymousUploadResponse:
    return AnonymousUploadResponse(
        id=str(file_record.id),
        name=file_record.name,
        size_bytes=file_record.size_bytes,
        mime_type=file_record.mime_type,
        folder_id=str(file_record.folder_id),
        uploaded_by=str(file_record.uploaded_by),
        current_version_id=str(file_record.current_version_id) if file_record.current_version_id else None,
    )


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


async def get_upload_request_by_token(db: AsyncSession, token: str, *, for_update: bool = False) -> UploadRequest:
    query = select(UploadRequest).where(UploadRequest.token_hash == hash_token(token))
    if for_update:
        query = query.with_for_update()
    result = await db.execute(query)
    upload_request = result.scalar_one_or_none()
    if not upload_request:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload request not found")
    return upload_request


def assert_request_accepts_upload(upload_request: UploadRequest) -> None:
    if not upload_request.is_active:
        raise HTTPException(status.HTTP_410_GONE, "Upload request is disabled")
    if upload_request.expires_at and upload_request.expires_at < datetime.utcnow():
        raise HTTPException(status.HTTP_410_GONE, "Upload request has expired")
    if upload_request.max_uses is not None and upload_request.use_count >= upload_request.max_uses:
        raise HTTPException(status.HTTP_410_GONE, "Upload request maximum use count reached")


@router.post("", response_model=UploadRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_upload_request(
    data: CreateUploadRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create a tokenized public upload request for a folder."""
    await get_folder_or_404(db, data.folder_id)
    await require_permission(db, user, "folder", data.folder_id, "manager")

    token = secrets.token_urlsafe(32)
    upload_request = UploadRequest(
        token_hash=hash_token(token),
        title=data.title.strip() if data.title else None,
        folder_id=data.folder_id,
        created_by_id=user.id,
        expires_at=data.expires_at,
        max_uses=data.max_uses,
        use_count=0,
        is_active=True,
    )
    db.add(upload_request)
    await db.commit()
    await db.refresh(upload_request)
    return request_response(upload_request, token=token)


@router.get("", response_model=list[UploadRequestResponse])
async def list_upload_requests(
    folder_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List upload requests the current user can manage."""
    query = select(UploadRequest).order_by(UploadRequest.created_at.desc())
    if folder_id:
        query = query.where(UploadRequest.folder_id == folder_id)
    result = await db.execute(query)
    requests = []
    for upload_request in result.scalars().all():
        try:
            await require_permission(db, user, "folder", upload_request.folder_id, "manager")
        except HTTPException:
            continue
        requests.append(request_response(upload_request))
    return requests


@router.delete("/{request_id}", response_model=UploadRequestResponse)
async def disable_upload_request(
    request_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Disable an upload request link."""
    result = await db.execute(select(UploadRequest).where(UploadRequest.id == request_id))
    upload_request = result.scalar_one_or_none()
    if not upload_request:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload request not found")
    await require_permission(db, user, "folder", upload_request.folder_id, "manager")
    upload_request.is_active = False
    upload_request.disabled_at = datetime.utcnow()
    await db.commit()
    await db.refresh(upload_request)
    return request_response(upload_request)


@router.get("/public/{token}", response_model=PublicUploadRequestResponse)
async def get_public_upload_request(
    token: str,
    db: AsyncSession = Depends(get_db),
):
    """Return public upload request metadata without authentication."""
    upload_request = await get_upload_request_by_token(db, token)
    assert_request_accepts_upload(upload_request)
    return PublicUploadRequestResponse(
        title=upload_request.title,
        expires_at=upload_request.expires_at.isoformat() if upload_request.expires_at else None,
        max_uses=upload_request.max_uses,
        use_count=upload_request.use_count,
        is_active=upload_request.is_active,
    )


@router.post("/public/{token}/upload", response_model=AnonymousUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_to_public_request(
    token: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload a file through a tokenized upload request without authentication."""
    upload_request = await get_upload_request_by_token(db, token, for_update=True)
    assert_request_accepts_upload(upload_request)
    folder = await get_folder_or_404(db, upload_request.folder_id)

    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {MAX_FILE_SIZE} bytes")

    mime_type = file.content_type or "application/octet-stream"
    if mime_type in BLOCKED_MIME_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "File type is blocked")
    await ensure_storage_quota(db, folder.workspace_id, len(contents))

    file_hash = compute_sha256(contents)
    file_record = FileRecord(
        name=file.filename or "upload",
        mime_type=mime_type,
        size_bytes=len(contents),
        hash_sha256=file_hash,
        folder_id=upload_request.folder_id,
        uploaded_by=upload_request.created_by_id,
    )
    db.add(file_record)
    await db.flush()

    version = FileVersion(
        file_id=file_record.id,
        version_number=1,
        storage_key=f"{file_record.id}/1",
        size_bytes=len(contents),
        hash_sha256=file_hash,
        created_by_id=upload_request.created_by_id,
        virus_scan_status="pending",
    )
    db.add(version)
    await db.flush()
    file_record.current_version_id = version.id

    client = get_minio_client()
    client.put_object(
        Bucket=get_bucket(),
        Key=version.storage_key,
        Body=io.BytesIO(contents),
        ContentLength=len(contents),
        ContentType=mime_type,
    )
    upload_request.use_count += 1
    await db.commit()
    await db.refresh(file_record)
    try:
        task_virus_scan.delay(str(version.id))
    except Exception:
        logger.exception("Failed to queue mandatory malware scan for file_version_id=%s", version.id)
    try:
        task_index_file.delay(str(version.id))
    except Exception:
        logger.exception("Failed to queue indexing for file_version_id=%s", version.id)
    return anonymous_upload_response(file_record)
