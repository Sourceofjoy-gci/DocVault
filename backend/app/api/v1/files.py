"""File upload, download, preview, and management endpoints."""

import hashlib
import io
import logging
import mimetypes
import uuid
from datetime import datetime
from pathlib import PurePath

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import select, and_, delete, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
from app.config import settings
import app.models as models
from app.core.storage import get_minio_client, get_bucket
from app.models import User, FileRecord, FileVersion, Folder, LegalHold, FileStar, MetadataValue
from app.services.permissions import (
    PERMISSION_RANK,
    can_perform_action,
    filter_accessible_files,
    require_action,
    require_permission,
)
from app.services.metadata import parse_metadata_payload, validate_metadata_payload
from app.services.zip_import import read_zip_entries
from app.services.barcode import generate_qr_svg, normalize_barcode_format, normalize_barcode_value
from app.services.storage_quota import ensure_storage_quota

try:
    from app.tasks.audit import log_audit
    from app.tasks.files import task_index_file, task_virus_scan
    _audit_available = True
except ImportError:
    _audit_available = False
    log_audit = None
    task_index_file = None
    task_virus_scan = None


router = APIRouter(prefix="/files", tags=["files"])
logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 100 * 1024 * 1024  # 100 MB
BLOCKED_MIME_TYPES = {
    "application/x-msdownload",
    "application/x-msdos-program",
    "application/x-dosexec",
    "application/x-sh",
    "text/x-sh",
}
BLOCKED_FILE_EXTENSIONS = {".bat", ".cmd", ".com", ".exe", ".msi", ".scr", ".sh"}
PREVIEW_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "application/pdf",
}


def is_blocked_file_type(file_name: str, mime_type: str) -> bool:
    """Reject executable/script types independently of platform MIME mappings."""
    return (
        mime_type in BLOCKED_MIME_TYPES
        or PurePath(file_name).suffix.lower() in BLOCKED_FILE_EXTENSIONS
    )


# ── Request/Response models ──────────────────────────────────────────────────

class UploadResponse(BaseModel):
    id: str
    name: str
    size_bytes: int
    mime_type: str
    folder_id: str
    uploaded_by: str
    current_version_id: str | None
    duplicate: bool = False
    existing_id: str | None = None

    model_config = {"from_attributes": True}


class ZipFolderResponse(BaseModel):
    id: str
    name: str
    parent_id: str | None
    workspace_id: str


class ZipExtractResponse(BaseModel):
    extracted: bool = True
    root_folder: ZipFolderResponse
    folders: list[ZipFolderResponse]
    files: list[UploadResponse]


class FileInfoResponse(BaseModel):
    id: str
    name: str
    size_bytes: int
    mime_type: str
    folder_id: str
    uploaded_by: str
    current_version_id: str | None
    created_at: str
    updated_at: str
    is_deleted: bool
    deleted_at: str | None
    is_starred: bool = False
    lifecycle_state: str = "active"
    retention_category_id: str | None = None
    version_retention_count: int | None = None
    version_retention_days: int | None = None
    barcode_value: str | None = None
    barcode_format: str | None = None
    barcode_detected_at: str | None = None

    model_config = {"from_attributes": True}


class SharedFileResponse(FileInfoResponse):
    permission_level: str
    shared_by: str
    shared_at: str


class SharedItemResponse(BaseModel):
    resource_type: str
    id: str
    name: str
    permission_level: str
    shared_by: str
    shared_at: str
    created_at: str
    updated_at: str
    is_deleted: bool
    deleted_at: str | None
    parent_id: str | None = None
    workspace_id: str | None = None
    created_by_id: str | None = None
    size_bytes: int | None = None
    mime_type: str | None = None
    folder_id: str | None = None
    uploaded_by: str | None = None
    current_version_id: str | None = None
    is_starred: bool = False
    lifecycle_state: str | None = None
    retention_category_id: str | None = None
    version_retention_count: int | None = None
    version_retention_days: int | None = None
    barcode_value: str | None = None
    barcode_format: str | None = None
    barcode_detected_at: str | None = None


class FileVersionResponse(BaseModel):
    id: str
    file_id: str
    version_number: int
    size_bytes: int
    hash_sha256: str
    created_at: str
    created_by_id: str
    created_by_email: str | None = None
    created_by_display_name: str | None = None
    change_note: str | None
    is_current: bool = False
    restored_from_version_id: str | None = None

    model_config = {"from_attributes": True}


class RenameFile(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("File name cannot be empty")
        return v.strip()


class MoveFile(BaseModel):
    folder_id: uuid.UUID


class TransferOwnership(BaseModel):
    new_owner_id: uuid.UUID


class BarcodeAssignment(BaseModel):
    value: str
    format: str = "qr"

    @field_validator("value")
    @classmethod
    def validate_value(cls, value: str) -> str:
        try:
            return normalize_barcode_value(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("format")
    @classmethod
    def validate_format(cls, value: str) -> str:
        try:
            return normalize_barcode_format(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc


class BarcodeResponse(BaseModel):
    file_id: str
    barcode_value: str
    barcode_format: str
    barcode_detected_at: str | None
    qr_svg: str


class PreviewResponse(BaseModel):
    url: str
    expires_in: int = 3600


class StarResponse(BaseModel):
    file_id: str
    starred: bool


# ── Helpers ───────────────────────────────────────────────────────────────────

async def get_file_or_404(
    db: AsyncSession,
    file_id: uuid.UUID,
    include_deleted: bool = False,
    *,
    for_update: bool = False,
) -> FileRecord:
    query = select(FileRecord).where(FileRecord.id == file_id)
    if not include_deleted:
        query = query.where(FileRecord.is_deleted == False)
    if for_update:
        query = query.with_for_update()
    result = await db.execute(query)
    file = result.scalar_one_or_none()
    if not file:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return file


async def get_folder_or_404(db: AsyncSession, folder_id: uuid.UUID) -> Folder:
    result = await db.execute(
        select(Folder).where(
            and_(Folder.id == folder_id, Folder.is_deleted == False)
        )
    )
    folder = result.scalar_one_or_none()
    if not folder:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")
    return folder


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_info_response(file_record: FileRecord, is_starred: bool = False) -> FileInfoResponse:
    return FileInfoResponse(
        id=str(file_record.id),
        name=file_record.name,
        size_bytes=file_record.size_bytes,
        mime_type=file_record.mime_type,
        folder_id=str(file_record.folder_id),
        uploaded_by=str(file_record.uploaded_by),
        current_version_id=str(file_record.current_version_id) if file_record.current_version_id else None,
        created_at=file_record.created_at.isoformat(),
        updated_at=file_record.updated_at.isoformat(),
        is_deleted=file_record.is_deleted,
        deleted_at=file_record.deleted_at.isoformat() if file_record.deleted_at else None,
        is_starred=is_starred,
        lifecycle_state=getattr(file_record, "lifecycle_state", "active"),
        retention_category_id=str(file_record.retention_category_id) if getattr(file_record, "retention_category_id", None) else None,
        version_retention_count=getattr(file_record, "version_retention_count", None),
        version_retention_days=getattr(file_record, "version_retention_days", None),
        barcode_value=getattr(file_record, "barcode_value", None),
        barcode_format=getattr(file_record, "barcode_format", None),
        barcode_detected_at=file_record.barcode_detected_at.isoformat() if getattr(file_record, "barcode_detected_at", None) else None,
    )


def shared_file_item_response(file_record: FileRecord, grant, is_starred: bool = False) -> SharedItemResponse:
    info = file_info_response(file_record, is_starred=is_starred)
    return SharedItemResponse(
        resource_type="file",
        permission_level=grant.permission_level,
        shared_by=str(grant.granted_by_id),
        shared_at=grant.created_at.isoformat(),
        **info.model_dump(),
    )


def shared_folder_item_response(folder: Folder, grant) -> SharedItemResponse:
    return SharedItemResponse(
        resource_type="folder",
        id=str(folder.id),
        name=folder.name,
        parent_id=str(folder.parent_id) if folder.parent_id else None,
        workspace_id=str(folder.workspace_id),
        created_by_id=str(folder.created_by_id),
        created_at=folder.created_at.isoformat(),
        updated_at=folder.updated_at.isoformat(),
        is_deleted=folder.is_deleted,
        deleted_at=folder.deleted_at.isoformat() if folder.deleted_at else None,
        permission_level=grant.permission_level,
        shared_by=str(grant.granted_by_id),
        shared_at=grant.created_at.isoformat(),
    )


def best_shared_grants(grants: list) -> list:
    selected: dict[tuple[str, uuid.UUID], object] = {}

    def grant_rank(grant) -> tuple[int, int, datetime]:
        return (
            PERMISSION_RANK.get(grant.permission_level, 0),
            1 if grant.subject_type == "user" else 0,
            grant.created_at,
        )

    for grant in grants:
        key = (grant.resource_type, grant.resource_id)
        current = selected.get(key)
        if current is None or grant_rank(grant) > grant_rank(current):
            selected[key] = grant

    return sorted(selected.values(), key=lambda grant: grant.created_at, reverse=True)


def barcode_response(file_record: FileRecord) -> BarcodeResponse:
    value = getattr(file_record, "barcode_value", None)
    if not value:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Barcode not found")
    return BarcodeResponse(
        file_id=str(file_record.id),
        barcode_value=value,
        barcode_format=getattr(file_record, "barcode_format", None) or "qr",
        barcode_detected_at=file_record.barcode_detected_at.isoformat() if getattr(file_record, "barcode_detected_at", None) else None,
        qr_svg=generate_qr_svg(value),
    )


async def get_current_version_or_404(db: AsyncSession, file_record: FileRecord) -> FileVersion:
    if not file_record.current_version_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No current version")

    v_result = await db.execute(
        select(FileVersion).where(FileVersion.id == file_record.current_version_id)
    )
    version: FileVersion = v_result.scalar_one_or_none()
    if not version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    ensure_version_not_quarantined(version)
    return version


def ensure_previewable(file_record: FileRecord) -> None:
    if file_record.mime_type not in PREVIEW_MIME_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Preview not available for this file type")


def storage_body(storage_object):
    if isinstance(storage_object, dict):
        return storage_object.get("Body")
    return storage_object


def iter_storage_chunks(storage_object, chunk_size: int = 1024 * 1024):
    body = storage_body(storage_object)
    if body is None:
        return

    if hasattr(body, "iter_chunks"):
        for chunk in body.iter_chunks(chunk_size):
            if chunk:
                yield chunk
        return

    if hasattr(body, "read_chunk"):
        for chunk in body.read_chunk(chunk_size):
            if chunk:
                yield chunk
        return

    while True:
        chunk = body.read(chunk_size)
        if not chunk:
            break
        yield chunk


def close_storage_object(storage_object) -> None:
    body = storage_body(storage_object)
    close = getattr(body, "close", None)
    if close:
        close()


def file_version_response(version: FileVersion, file_record: FileRecord, creator: User | None = None) -> FileVersionResponse:
    return FileVersionResponse(
        id=str(version.id),
        file_id=str(version.file_id),
        version_number=version.version_number,
        size_bytes=version.size_bytes,
        hash_sha256=version.hash_sha256,
        created_at=version.created_at.isoformat(),
        created_by_id=str(version.created_by_id),
        created_by_email=creator.email if creator else None,
        created_by_display_name=creator.display_name if creator else None,
        change_note=version.change_note,
        is_current=file_record.current_version_id == version.id,
        restored_from_version_id=str(version.restored_from_version_id) if version.restored_from_version_id else None,
    )


def ensure_version_not_quarantined(version: FileVersion) -> None:
    scan_status = getattr(version, "virus_scan_status", None)
    if scan_status in {"quarantined", "infected"}:
        raise HTTPException(423, "File is quarantined")
    if settings.MALWARE_SCAN_REQUIRED and scan_status != "clean":
        raise HTTPException(423, "File has not passed malware scanning")


def queue_virus_scan(file_version_id: uuid.UUID | str | None) -> None:
    if not task_virus_scan or not file_version_id:
        return
    try:
        task_virus_scan.delay(str(file_version_id))
    except Exception:
        logger.exception("Failed to queue mandatory malware scan for file_version_id=%s", file_version_id)


async def enforce_data_protection_policy(db: AsyncSession, file_id: uuid.UUID, operation: str) -> None:
    result = await db.execute(
        select(models.DataProtectionPolicy).where(
            and_(
                models.DataProtectionPolicy.resource_type == "file",
                models.DataProtectionPolicy.resource_id == file_id,
            )
        )
    )
    policy = result.scalar_one_or_none()
    if not policy:
        return
    if operation == "download" and policy.downloads_disabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Download restricted by data protection policy")
    if operation == "preview" and policy.previews_disabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Preview restricted by data protection policy")


# ── Endpoints ─────────────────────────────────────────────────────────────────

def zip_folder_response(folder: Folder) -> ZipFolderResponse:
    return ZipFolderResponse(
        id=str(folder.id),
        name=folder.name,
        parent_id=str(folder.parent_id) if folder.parent_id else None,
        workspace_id=str(folder.workspace_id),
    )


async def get_or_create_child_folder(
    db: AsyncSession,
    name: str,
    workspace_id: uuid.UUID,
    parent_id: uuid.UUID | None,
    user_id: uuid.UUID,
) -> Folder:
    parent_filter = Folder.parent_id.is_(None) if parent_id is None else Folder.parent_id == parent_id
    result = await db.execute(
        select(Folder)
        .where(
            and_(
                Folder.workspace_id == workspace_id,
                parent_filter,
                Folder.name == name,
                Folder.is_deleted == False,  # noqa: E712
            )
        )
        .order_by(Folder.created_at.asc())
        .limit(1)
    )
    folder = result.scalar_one_or_none()
    if folder:
        return folder
    folder = Folder(
        name=name,
        workspace_id=workspace_id,
        parent_id=parent_id,
        created_by_id=user_id,
    )
    db.add(folder)
    await db.flush()
    return folder


@router.post("/upload", response_model=UploadResponse | ZipExtractResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(...),
    folder_id: uuid.UUID | None = Form(default=None),
    metadata_values: str | None = Form(default=None),
    zip_mode: str = Form(default="keep"),
    replace_version_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Upload a file to a folder. Computes SHA256 for deduplication."""
    folder = await get_folder_or_404(db, folder_id)
    await require_permission(db, user, "folder", folder_id, "contributor")
    parsed_metadata = parse_metadata_payload(metadata_values)
    validated_metadata = await validate_metadata_payload(db, folder.workspace_id, parsed_metadata)

    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {MAX_FILE_SIZE} bytes")

    file_hash = compute_sha256(contents)
    file_size = len(contents)
    mime_type = file.content_type or "application/octet-stream"
    original_name = file.filename or "unknown"
    if is_blocked_file_type(original_name, mime_type):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "File type is blocked")

    if zip_mode not in {"keep", "extract"}:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "zip_mode must be 'keep' or 'extract'")

    if zip_mode == "extract":
        is_zip = mime_type in {"application/zip", "application/x-zip-compressed", "multipart/x-zip"} or original_name.lower().endswith(".zip")
        if not is_zip:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Extract mode requires a ZIP file")

        entries = read_zip_entries(contents)
        if not entries:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "ZIP file does not contain extractable files")
        if any(
            is_blocked_file_type(
                entry.file_name,
                mimetypes.guess_type(entry.file_name)[0] or "application/octet-stream",
            )
            for entry in entries
        ):
            raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "ZIP contains a blocked file type")
        await ensure_storage_quota(db, folder.workspace_id, sum(len(entry.data) for entry in entries))

        root_name = original_name.rsplit(".", 1)[0].strip() or "archive"
        root_folder = await get_or_create_child_folder(db, root_name, folder.workspace_id, folder.id, user.id)
        folder_cache: dict[tuple[str, ...], Folder] = {(): root_folder}
        created_folders: dict[uuid.UUID, Folder] = {root_folder.id: root_folder}
        extracted_files: list[UploadResponse] = []
        bucket = get_bucket()
        client = get_minio_client()

        for entry in entries:
            parent_folder = root_folder
            path_key: list[str] = []
            for segment in entry.path_parts:
                path_key.append(segment)
                key_tuple = tuple(path_key)
                cached = folder_cache.get(key_tuple)
                if cached:
                    parent_folder = cached
                    continue
                parent_folder = await get_or_create_child_folder(
                    db,
                    segment,
                    folder.workspace_id,
                    parent_folder.id,
                    user.id,
                )
                folder_cache[key_tuple] = parent_folder
                created_folders[parent_folder.id] = parent_folder

            entry_hash = compute_sha256(entry.data)
            entry_mime = mimetypes.guess_type(entry.file_name)[0] or "application/octet-stream"
            file_record = FileRecord(
                name=entry.file_name,
                mime_type=entry_mime,
                size_bytes=len(entry.data),
                hash_sha256=entry_hash,
                folder_id=parent_folder.id,
                uploaded_by=user.id,
            )
            db.add(file_record)
            await db.flush()

            version = FileVersion(
                file_id=file_record.id,
                version_number=1,
                storage_key=f"{file_record.id}/1",
                size_bytes=len(entry.data),
                hash_sha256=entry_hash,
                created_by_id=user.id,
                virus_scan_status="pending",
            )
            db.add(version)
            await db.flush()
            file_record.current_version_id = version.id

            for field_id, value in validated_metadata.items():
                db.add(MetadataValue(file_id=file_record.id, field_id=uuid.UUID(field_id), value=value))

            client.put_object(
                Bucket=bucket,
                Key=version.storage_key,
                Body=io.BytesIO(entry.data),
                ContentLength=len(entry.data),
                ContentType=entry_mime,
            )
            extracted_files.append(
                UploadResponse(
                    id=str(file_record.id),
                    name=file_record.name,
                    size_bytes=file_record.size_bytes,
                    mime_type=file_record.mime_type,
                    folder_id=str(file_record.folder_id),
                    uploaded_by=str(file_record.uploaded_by),
                    current_version_id=str(file_record.current_version_id),
                    duplicate=False,
                    existing_id=None,
                )
            )

        await db.commit()
        for extracted_file in extracted_files:
            queue_virus_scan(extracted_file.current_version_id)
        if task_index_file:
            for extracted_file in extracted_files:
                if extracted_file.current_version_id:
                    try:
                        task_index_file.delay(extracted_file.current_version_id)
                    except Exception:
                        pass
        return ZipExtractResponse(
            root_folder=zip_folder_response(root_folder),
            folders=[zip_folder_response(folder) for folder in created_folders.values()],
            files=extracted_files,
        )

    await ensure_storage_quota(db, folder.workspace_id, file_size)

    # Duplicate detection
    dup_result = await db.execute(
        select(FileRecord).where(
            and_(
                FileRecord.hash_sha256 == file_hash,
                FileRecord.is_deleted == False,
            )
        )
    )
    accessible_duplicates = await filter_accessible_files(db, user, dup_result.scalars().all())
    existing = accessible_duplicates[0] if accessible_duplicates else None
    duplicate_source_version: FileVersion | None = None
    if existing and existing.current_version_id:
        source_version_result = await db.execute(
            select(FileVersion).where(FileVersion.id == existing.current_version_id)
        )
        duplicate_source_version = source_version_result.scalar_one_or_none()
    if existing and not duplicate_source_version:
        existing = None
    duplicate = duplicate_source_version is not None

    # This is the first version of the newly uploaded file record.
    version_number = 1

    # Create file record
    file_record = FileRecord(
        name=original_name,
        mime_type=mime_type,
        size_bytes=file_size,
        hash_sha256=file_hash,
        folder_id=folder_id,
        uploaded_by=user.id,
    )
    db.add(file_record)
    await db.flush()

    # Create version record
    storage_key = (
        duplicate_source_version.storage_key
        if duplicate_source_version
        else f"{file_record.id}/{version_number}"
    )
    version = FileVersion(
        file_id=file_record.id,
        version_number=version_number,
        storage_key=storage_key,
        size_bytes=file_size,
        hash_sha256=file_hash,
        created_by_id=user.id,
        virus_scan_status="pending",
    )
    db.add(version)
    await db.flush()

    file_record.current_version_id = version.id
    for field_id, value in validated_metadata.items():
        db.add(MetadataValue(file_id=file_record.id, field_id=uuid.UUID(field_id), value=value))

    # Upload to MinIO only if this content is not already stored.
    if not duplicate:
        bucket = get_bucket()
        client = get_minio_client()
        client.put_object(
            Bucket=bucket,
            Key=storage_key,
            Body=io.BytesIO(contents),
            ContentLength=file_size,
            ContentType=mime_type,
        )

    await db.commit()
    await db.refresh(file_record)
    queue_virus_scan(file_record.current_version_id)

    if task_index_file and file_record.current_version_id:
        try:
            task_index_file.delay(str(file_record.current_version_id))
        except Exception:
            pass

    if _audit_available and log_audit:
        log_audit.delay(
            user_id=str(user.id),
            action="upload",
            resource_type="file",
            resource_id=str(file_record.id),
        )

    return UploadResponse(
        id=str(file_record.id),
        name=file_record.name,
        size_bytes=file_record.size_bytes,
        mime_type=file_record.mime_type,
        folder_id=str(file_record.folder_id),
        uploaded_by=str(file_record.uploaded_by),
        current_version_id=str(file_record.current_version_id),
        duplicate=duplicate,
        existing_id=str(existing.id) if existing else None,
    )


@router.get("/starred", response_model=list[FileInfoResponse])
async def list_starred_files(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List files starred by the current user."""
    result = await db.execute(
        select(FileRecord)
        .join(FileStar, FileStar.file_id == FileRecord.id)
        .where(
            and_(
                FileStar.user_id == user.id,
                FileRecord.is_deleted == False,  # noqa: E712
            )
        )
        .order_by(FileStar.created_at.desc())
    )
    records = await filter_accessible_files(db, user, result.scalars().all())
    return [file_info_response(record, is_starred=True) for record in records]


@router.post("/{file_id}/star", response_model=StarResponse, status_code=status.HTTP_201_CREATED)
async def star_file(
    file_id: uuid.UUID,
    response: Response,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Star a file for the current user."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_record.id, "view")

    existing_result = await db.execute(
        select(FileStar).where(
            and_(
                FileStar.user_id == user.id,
                FileStar.file_id == file_record.id,
            )
        )
    )
    if existing_result.scalar_one_or_none():
        response.status_code = status.HTTP_200_OK
    else:
        db.add(FileStar(user_id=user.id, file_id=file_record.id))
        await db.commit()

    return StarResponse(file_id=str(file_record.id), starred=True)


@router.delete("/{file_id}/star", status_code=status.HTTP_204_NO_CONTENT)
async def unstar_file(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Remove the current user's star from a file."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_record.id, "view")

    result = await db.execute(
        select(FileStar).where(
            and_(
                FileStar.user_id == user.id,
                FileStar.file_id == file_record.id,
            )
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        await db.delete(existing)
        await db.commit()
    return None


@router.get("/trash", response_model=list[FileInfoResponse])
async def list_trash(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all trashed files for the current user across all workspaces."""
    result = await db.execute(
        select(FileRecord)
        .where(FileRecord.is_deleted == True)  # noqa: E712
        .order_by(FileRecord.deleted_at.desc())
    )
    records = [
        record
        for record in result.scalars().all()
        if await can_perform_action(
            db,
            user,
            "file",
            record.id,
            "restore",
            include_deleted=True,
        )
    ]
    return [
        FileInfoResponse(
            id=str(r.id),
            name=r.name,
            size_bytes=r.size_bytes,
            mime_type=r.mime_type,
            folder_id=str(r.folder_id),
            uploaded_by=str(r.uploaded_by),
            current_version_id=str(r.current_version_id) if r.current_version_id else None,
            created_at=r.created_at.isoformat(),
            updated_at=r.updated_at.isoformat(),
            is_deleted=r.is_deleted,
            deleted_at=r.deleted_at.isoformat() if r.deleted_at else None,
        )
        for r in records
    ]


@router.get("/shared-with-me", response_model=list[SharedItemResponse])
async def shared_with_me(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List files and folders shared with the current user."""
    from app.models import ResourcePermission

    group_ids_result = await db.execute(
        select(models.GroupMember.group_id).where(models.GroupMember.user_id == user.id)
    )
    group_ids = list(group_ids_result.scalars().all())
    subject_filters = [
        and_(
            ResourcePermission.subject_type == "user",
            ResourcePermission.subject_id == user.id,
        )
    ]
    if group_ids:
        subject_filters.append(
            and_(
                ResourcePermission.subject_type == "group",
                ResourcePermission.subject_id.in_(group_ids),
            )
        )

    grant_result = await db.execute(
        select(ResourcePermission).where(
            and_(
                ResourcePermission.resource_type.in_(("file", "folder")),
                or_(*subject_filters),
            )
        ).order_by(ResourcePermission.created_at.desc())
    )
    shared_items: list[SharedItemResponse] = []
    for grant in best_shared_grants(grant_result.scalars().all()):
        try:
            if grant.resource_type == "file":
                file_record = await get_file_or_404(db, grant.resource_id)
                await require_permission(db, user, "file", file_record.id, "viewer")
                if file_record.uploaded_by == user.id:
                    continue
                shared_items.append(shared_file_item_response(file_record, grant))
            elif grant.resource_type == "folder":
                folder = await get_folder_or_404(db, grant.resource_id)
                await require_permission(db, user, "folder", folder.id, "viewer")
                if folder.created_by_id == user.id:
                    continue
                shared_items.append(shared_folder_item_response(folder, grant))
        except HTTPException as exc:
            if exc.status_code in {
                status.HTTP_403_FORBIDDEN,
                status.HTTP_404_NOT_FOUND,
            }:
                continue
            raise
    return shared_items


@router.get("/barcode/{barcode_value}", response_model=FileInfoResponse)
async def lookup_file_by_barcode(
    barcode_value: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Find an accessible file by barcode or QR reference value."""
    try:
        normalized = normalize_barcode_value(barcode_value)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    result = await db.execute(
        select(FileRecord).where(
            and_(FileRecord.barcode_value == normalized, FileRecord.is_deleted == False)
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    accessible = await filter_accessible_files(db, user, [record])
    if not accessible:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return file_info_response(record)


@router.delete("/{file_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
async def permanently_delete_file(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Permanently delete a trashed file."""
    result = await db.execute(
        select(FileRecord).where(FileRecord.id == file_id).with_for_update()
    )
    file_record = result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")

    decision = await require_action(
        db, user, "file", file_record.id, "permanent_delete", include_deleted=True
    )
    if not file_record.is_deleted:
        raise HTTPException(status.HTTP_409_CONFLICT, "Move file to trash before permanent deletion")

    hold_result = await db.execute(
        select(LegalHold).where(
            and_(
                LegalHold.file_id == file_id,
                LegalHold.released_at.is_(None),
            )
        )
    )
    if hold_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "File is under legal hold and cannot be permanently deleted")

    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="file.permanently_deleted",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={
                "name": file_record.name,
                "owner_id": str(file_record.uploaded_by),
                "authorization_source": decision.source,
            },
        )
    )
    await db.flush()
    file_record.current_version_id = None
    await db.flush()
    await db.execute(delete(FileStar).where(FileStar.file_id == file_id))
    await db.execute(delete(FileVersion).where(FileVersion.file_id == file_id))
    await db.delete(file_record)
    await db.commit()
    return None


@router.post("/{file_id}/transfer-ownership", response_model=FileInfoResponse)
async def transfer_file_ownership(
    file_id: uuid.UUID,
    data: TransferOwnership,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Transfer file ownership to another active user."""
    file_record = await get_file_or_404(db, file_id, include_deleted=True)
    await require_action(
        db,
        user,
        "file",
        file_record.id,
        "transfer_ownership",
        include_deleted=True,
    )
    target_result = await db.execute(
        select(User).where(and_(User.id == data.new_owner_id, User.is_active == True))  # noqa: E712
    )
    target = target_result.scalar_one_or_none()
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "New owner not found")
    old_owner_id = file_record.uploaded_by
    file_record.uploaded_by = target.id
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="ownership.transfer",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={"from_user_id": str(old_owner_id), "to_user_id": str(target.id)},
        )
    )
    await db.commit()
    await db.refresh(file_record)
    return file_info_response(file_record)


@router.get("/{file_id}", name="download_file")
async def download_file(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Stream file from MinIO with Content-Disposition header."""
    file_record = await get_file_or_404(db, file_id, for_update=True)
    await require_action(db, user, "file", file_record.id, "download")

    if not file_record.current_version_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No current version")

    v_result = await db.execute(
        select(FileVersion).where(FileVersion.id == file_record.current_version_id)
    )
    version: FileVersion = v_result.scalar_one_or_none()
    if not version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    ensure_version_not_quarantined(version)
    await enforce_data_protection_policy(db, file_record.id, "download")

    bucket = get_bucket()
    client = get_minio_client()
    file_obj = client.get_object(Bucket=bucket, Key=version.storage_key)

    async def stream():
        try:
            for chunk in iter_storage_chunks(file_obj):
                yield chunk
        finally:
            close_storage_object(file_obj)

    headers = {
        "Content-Disposition": f'attachment; filename="{file_record.name}"',
        "Content-Type": file_record.mime_type,
        "Content-Length": str(version.size_bytes),
    }

    if _audit_available and log_audit:
        log_audit.delay(str(user.id), "download", "file", str(file_record.id))

    return StreamingResponse(stream(), headers=headers)


@router.get("/{file_id}/info", response_model=FileInfoResponse)
async def get_file_info(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Return file metadata without downloading."""
    file_record = await get_file_or_404(db, file_id, include_deleted=True)
    await require_action(db, user, "file", file_record.id, "view", include_deleted=True)
    return file_info_response(file_record)


@router.get("/{file_id}/barcode", response_model=BarcodeResponse)
async def get_file_barcode(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Return barcode metadata and QR display SVG for a file."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_record.id, "view")
    return barcode_response(file_record)


@router.post("/{file_id}/barcode", response_model=BarcodeResponse)
async def assign_file_barcode(
    file_id: uuid.UUID,
    data: BarcodeAssignment,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Assign a barcode or QR reference value to a file."""
    file_record = await get_file_or_404(db, file_id)
    await require_permission(db, user, "file", file_record.id, "editor")
    duplicate_result = await db.execute(
        select(FileRecord).where(
            and_(
                FileRecord.barcode_value == data.value,
                FileRecord.id != file_record.id,
                FileRecord.is_deleted == False,
            )
        )
    )
    if duplicate_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "Barcode value is already assigned")
    file_record.barcode_value = data.value
    file_record.barcode_format = data.format
    file_record.barcode_detected_at = datetime.utcnow()
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="barcode.assign",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={"barcode_value": data.value, "barcode_format": data.format},
        )
    )
    await db.commit()
    await db.refresh(file_record)
    return barcode_response(file_record)


@router.get("/{file_id}/versions", response_model=list[FileVersionResponse])
async def list_versions(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List all versions of a file."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_id, "view")
    result = await db.execute(
        select(FileVersion, User)
        .join(User, User.id == FileVersion.created_by_id)
        .where(FileVersion.file_id == file_id)
        .order_by(FileVersion.version_number)
    )
    return [file_version_response(version, file_record, creator) for version, creator in result.all()]


@router.post("/{file_id}/versions", response_model=FileVersionResponse, status_code=status.HTTP_201_CREATED)
async def upload_new_version(
    file_id: uuid.UUID,
    file: UploadFile = File(...),
    change_note: str | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Upload a new version of an existing file."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_record.id, "upload_version")

    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {MAX_FILE_SIZE} bytes")

    file_hash = compute_sha256(contents)
    file_size = len(contents)
    mime_type = file.content_type or file_record.mime_type
    folder = await get_folder_or_404(db, file_record.folder_id)
    await ensure_storage_quota(db, folder.workspace_id, file_size)

    v_result = await db.execute(
        select(FileVersion).where(FileVersion.file_id == file_id)
    )
    existing_versions = v_result.scalars().all()
    max_vn = max((v.version_number for v in existing_versions), default=0)
    new_version_number = max_vn + 1

    storage_key = f"{file_id}/{new_version_number}"
    new_version = FileVersion(
        file_id=file_id,
        version_number=new_version_number,
        storage_key=storage_key,
        size_bytes=file_size,
        hash_sha256=file_hash,
        created_by_id=user.id,
        change_note=change_note,
        virus_scan_status="pending",
    )
    db.add(new_version)
    await db.flush()

    file_record.current_version_id = new_version.id
    file_record.size_bytes = file_size
    file_record.hash_sha256 = file_hash

    bucket = get_bucket()
    client = get_minio_client()
    client.put_object(
        Bucket=bucket,
        Key=storage_key,
        Body=io.BytesIO(contents),
        ContentLength=file_size,
        ContentType=mime_type,
    )

    await db.commit()
    await db.refresh(new_version)
    queue_virus_scan(new_version.id)
    if task_index_file:
        try:
            task_index_file.delay(str(new_version.id))
        except Exception:
            pass
    return file_version_response(new_version, file_record, user)


@router.post("/{file_id}/restore/{version_id}", status_code=status.HTTP_201_CREATED)
async def restore_version(
    file_id: uuid.UUID,
    version_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Restore a specific old version as a new version."""
    file_record = await get_file_or_404(db, file_id)
    await require_permission(db, user, "file", file_record.id, "editor")

    v_result = await db.execute(
        select(FileVersion).where(
            and_(FileVersion.id == version_id, FileVersion.file_id == file_id)
        )
    )
    old_version: FileVersion = v_result.scalar_one_or_none()
    if not old_version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    folder = await get_folder_or_404(db, file_record.folder_id)
    await ensure_storage_quota(db, folder.workspace_id, old_version.size_bytes)

    all_v_result = await db.execute(
        select(FileVersion).where(FileVersion.file_id == file_id)
    )
    all_versions = all_v_result.scalars().all()
    max_vn = max((v.version_number for v in all_versions), default=0)
    new_version_number = max_vn + 1

    bucket = get_bucket()
    client = get_minio_client()
    old_obj = client.get_object(Bucket=bucket, Key=old_version.storage_key)
    try:
        body = storage_body(old_obj)
        if body is None:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Stored version is unavailable")
        old_data = body.read()
    finally:
        close_storage_object(old_obj)

    storage_key = f"{file_id}/{new_version_number}"
    new_version = FileVersion(
        file_id=file_id,
        version_number=new_version_number,
        storage_key=storage_key,
        size_bytes=old_version.size_bytes,
        hash_sha256=old_version.hash_sha256,
        created_by_id=user.id,
        change_note=f"Restored from version {old_version.version_number}",
        restored_from_version_id=old_version.id,
        virus_scan_status=old_version.virus_scan_status,
        virus_scan_at=old_version.virus_scan_at,
    )
    db.add(new_version)
    await db.flush()

    file_record.current_version_id = new_version.id
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="version.restore",
            resource_type="file",
            resource_id=file_record.id,
            metadata_={
                "source_version_id": str(old_version.id),
                "new_version_id": str(new_version.id),
                "source_version_number": old_version.version_number,
                "new_version_number": new_version_number,
            },
        )
    )

    client.put_object(
        Bucket=bucket,
        Key=storage_key,
        Body=io.BytesIO(old_data),
        ContentLength=old_version.size_bytes,
        ContentType=file_record.mime_type,
    )

    await db.commit()
    await db.refresh(new_version)
    if task_index_file:
        try:
            task_index_file.delay(str(new_version.id))
        except Exception:
            pass
    return {"message": f"Restored version {old_version.version_number} as version {new_version_number}", "version_id": str(new_version.id)}


@router.patch("/{file_id}", response_model=FileInfoResponse)
async def rename_file(
    file_id: uuid.UUID,
    data: RenameFile,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Rename a file."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_record.id, "rename")
    file_record.name = data.name
    await db.commit()
    await db.refresh(file_record)
    return FileInfoResponse(
        id=str(file_record.id),
        name=file_record.name,
        size_bytes=file_record.size_bytes,
        mime_type=file_record.mime_type,
        folder_id=str(file_record.folder_id),
        uploaded_by=str(file_record.uploaded_by),
        current_version_id=str(file_record.current_version_id) if file_record.current_version_id else None,
        created_at=file_record.created_at.isoformat(),
        updated_at=file_record.updated_at.isoformat(),
        is_deleted=file_record.is_deleted,
        deleted_at=file_record.deleted_at.isoformat() if file_record.deleted_at else None,
    )


@router.post("/{file_id}/move", response_model=FileInfoResponse)
async def move_file(
    file_id: uuid.UUID,
    data: MoveFile,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Move file to another folder."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_record.id, "move")
    await get_folder_or_404(db, data.folder_id)
    await require_action(db, user, "folder", data.folder_id, "move_into")
    file_record.folder_id = data.folder_id
    await db.commit()
    await db.refresh(file_record)
    return FileInfoResponse(
        id=str(file_record.id),
        name=file_record.name,
        size_bytes=file_record.size_bytes,
        mime_type=file_record.mime_type,
        folder_id=str(file_record.folder_id),
        uploaded_by=str(file_record.uploaded_by),
        current_version_id=str(file_record.current_version_id) if file_record.current_version_id else None,
        created_at=file_record.created_at.isoformat(),
        updated_at=file_record.updated_at.isoformat(),
        is_deleted=file_record.is_deleted,
        deleted_at=file_record.deleted_at.isoformat() if file_record.deleted_at else None,
    )


@router.delete("/{file_id}")
async def soft_delete_file(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Soft-delete a file (move to trash)."""
    file_record = await get_file_or_404(db, file_id, for_update=True)
    await require_action(db, user, "file", file_record.id, "trash")
    # Check for active legal holds — file under litigation cannot be deleted
    hold_result = await db.execute(
        select(LegalHold).where(
            and_(
                LegalHold.file_id == file_id,
                LegalHold.released_at.is_(None),  # active hold
            )
        )
    )
    if hold_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "File is under legal hold and cannot be deleted")
    file_record.is_deleted = True
    file_record.deleted_at = datetime.utcnow()
    file_record.lifecycle_state = "in_trash"
    await db.commit()
    if _audit_available and log_audit:
        log_audit.delay(str(user.id), "delete", "file", str(file_record.id))
    return {"message": "File moved to trash"}


@router.post("/{file_id}/restore")
async def restore_file(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Restore a file from trash."""
    result = await db.execute(select(FileRecord).where(FileRecord.id == file_id))
    file_record = result.scalar_one_or_none()
    if not file_record:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    await require_action(db, user, "file", file_record.id, "restore", include_deleted=True)
    file_record.is_deleted = False
    file_record.deleted_at = None
    file_record.lifecycle_state = "active"
    await db.commit()
    if _audit_available and log_audit:
        log_audit.delay(str(user.id), "restore", "file", str(file_record.id))
    return {"message": "File restored successfully"}


@router.get("/{file_id}/preview", response_model=PreviewResponse)
async def get_preview_url(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Get an authenticated API URL for previewable images and PDFs."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_record.id, "preview")

    await get_current_version_or_404(db, file_record)
    await enforce_data_protection_policy(db, file_record.id, "preview")
    ensure_previewable(file_record)

    return PreviewResponse(url=f"{settings.API_V1_PREFIX}/files/{file_id}/preview/content", expires_in=3600)


@router.get("/{file_id}/preview/content")
async def preview_file_content(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Stream previewable file content through the API without exposing MinIO."""
    file_record = await get_file_or_404(db, file_id)
    await require_action(db, user, "file", file_record.id, "preview")

    version = await get_current_version_or_404(db, file_record)
    await enforce_data_protection_policy(db, file_record.id, "preview")
    ensure_previewable(file_record)

    client = get_minio_client()
    file_obj = client.get_object(Bucket=get_bucket(), Key=version.storage_key)

    async def stream():
        try:
            for chunk in iter_storage_chunks(file_obj):
                yield chunk
        finally:
            close_storage_object(file_obj)

    headers = {
        "Content-Disposition": f'inline; filename="{file_record.name}"',
        "Content-Type": file_record.mime_type,
        "Content-Length": str(version.size_bytes),
        "Cache-Control": "private, max-age=300",
    }
    return StreamingResponse(stream(), headers=headers, media_type=file_record.mime_type)
