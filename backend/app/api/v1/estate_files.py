"""Estate file digitisation endpoints."""

import re
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models
from app.api.deps import get_current_active_user, get_db
from app.models import EstateFile, Folder, User, Workspace
from app.services import rbac
from app.services.permissions import can_perform_action, require_permission

router = APIRouter(prefix="/estate-files", tags=["estate-files"])

VALID_STATUSES = {"draft", "captured", "submitted_quality_check", "reviewed", "verified", "needs_correction", "returned_for_correction"}
ROOT_FOLDER_NAME = "Estate Files"
SCAN_FOLDER_SEGMENTS = {
    "file_cover": "01_File_Cover",
    "beneficiary_sheet": "01_File_Cover",
    "folio_register": "01_File_Cover",
    "preliminary_documents": "02_Preliminary_Documents",
    "letters_of_administration": "03_Letters_of_Administration",
    "accounts": "04_Accounts",
    "transfers": "05_Transfers",
    "receipts_and_payments": "06_Receipts_and_Payments",
    "correspondence": "07_Correspondence",
    "other_documents": "08_Other_Documents",
}


class FolderReference(BaseModel):
    id: str
    name: str
    parent_id: str | None = None
    workspace_id: str


class DuplicateCandidate(BaseModel):
    id: str
    estate_file_no: str
    deceased_full_name: str
    masters_number: str | None = None
    folder_id: str
    folder_name: str


class EstateFileCreate(BaseModel):
    workspace_id: uuid.UUID
    estate_file_no: str
    deceased_first_names: str
    deceased_surname: str
    masters_number: str | None = None
    digitisation_status: str = "draft"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("estate_file_no", "deceased_first_names", "deceased_surname")
    @classmethod
    def required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Primary identifier fields are required")
        return value

    @field_validator("masters_number")
    @classmethod
    def optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("digitisation_status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        normalized = value.strip().lower().replace(" ", "_").replace("-", "_")
        if normalized not in VALID_STATUSES:
            raise ValueError(f"digitisation_status must be one of: {', '.join(sorted(VALID_STATUSES))}")
        return normalized


class EstateFileUpdate(BaseModel):
    estate_file_no: str | None = None
    deceased_first_names: str | None = None
    deceased_surname: str | None = None
    masters_number: str | None = None
    digitisation_status: str | None = None
    metadata: dict[str, Any] | None = None

    @field_validator("estate_file_no", "deceased_first_names", "deceased_surname")
    @classmethod
    def optional_required_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Name fields cannot be blank")
        return value

    @field_validator("masters_number")
    @classmethod
    def optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("digitisation_status")
    @classmethod
    def valid_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower().replace(" ", "_").replace("-", "_")
        if normalized not in VALID_STATUSES:
            raise ValueError(f"digitisation_status must be one of: {', '.join(sorted(VALID_STATUSES))}")
        return normalized

    @model_validator(mode="after")
    def require_update(self) -> "EstateFileUpdate":
        if (
            self.estate_file_no is None
            and self.deceased_first_names is None
            and self.deceased_surname is None
            and self.masters_number is None
            and self.digitisation_status is None
            and self.metadata is None
        ):
            raise ValueError("At least one field is required")
        return self


class EstateFileResponse(BaseModel):
    id: str
    workspace_id: str
    folder_id: str
    estate_file_no: str
    deceased_first_names: str
    deceased_surname: str
    deceased_full_name: str
    masters_number: str | None
    folder_name: str
    folder_path: list[FolderReference]
    scan_folders: dict[str, FolderReference]
    digitisation_status: str
    metadata: dict[str, Any]
    duplicate_candidates: list[DuplicateCandidate] = []
    created_by_id: str
    updated_by_id: str | None
    assigned_to_id: str | None = None
    submitted_at: str | None = None
    reviewed_by_id: str | None = None
    reviewed_at: str | None = None
    verified_by_id: str | None = None
    verified_at: str | None = None
    created_at: str
    updated_at: str


class WorkflowActionRequest(BaseModel):
    remarks: str | None = None


class ReturnCorrectionRequest(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def required_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A correction reason is required")
        return value


class AssignEstateFileRequest(BaseModel):
    assigned_to_id: uuid.UUID
    comment: str | None = None


class PhysicalMovementRequest(BaseModel):
    movement_status: str
    physical_file_location: str | None = None
    box_number: str | None = None
    shelf_number: str | None = None
    registry_room: str | None = None
    comment: str | None = None

    @field_validator("movement_status")
    @classmethod
    def required_status(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("movement_status is required")
        return value


def safe_folder_segment(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    normalized = re.sub(r"_+", "_", normalized).strip("._-")
    return normalized[:120] or "Unknown"


def estate_folder_name(estate_file_no: str, first_names: str, surname: str) -> str:
    return "_".join(
        [
            safe_folder_segment(estate_file_no),
            safe_folder_segment(first_names),
            safe_folder_segment(surname),
        ]
    )[:255]


def folder_reference(folder: Folder) -> FolderReference:
    return FolderReference(
        id=str(folder.id),
        name=folder.name,
        parent_id=str(folder.parent_id) if folder.parent_id else None,
        workspace_id=str(folder.workspace_id),
    )


def duplicate_reference(record: EstateFile) -> DuplicateCandidate:
    return DuplicateCandidate(
        id=str(record.id),
        estate_file_no=record.estate_file_no,
        deceased_full_name=record.deceased_full_name,
        masters_number=record.masters_number,
        folder_id=str(record.folder_id),
        folder_name=record.folder_name,
    )


async def get_or_create_child_folder(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    parent_id: uuid.UUID | None,
    name: str,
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


async def next_available_child_name(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    parent_id: uuid.UUID,
    desired_name: str,
) -> str:
    desired_name = desired_name[:240]
    result = await db.execute(
        select(Folder.name).where(
            and_(
                Folder.workspace_id == workspace_id,
                Folder.parent_id == parent_id,
                Folder.name.like(f"{desired_name}%"),
                Folder.is_deleted == False,  # noqa: E712
            )
        )
    )
    existing = set(result.scalars().all())
    if desired_name not in existing:
        return desired_name

    suffix = 2
    while f"{desired_name}_{suffix}" in existing:
        suffix += 1
    return f"{desired_name}_{suffix}"


async def duplicate_candidates(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    estate_file_no: str,
    deceased_full_name: str,
    masters_number: str | None,
    exclude_id: uuid.UUID | None = None,
) -> list[EstateFile]:
    checks = [
        EstateFile.estate_file_no == estate_file_no,
        func.lower(EstateFile.deceased_full_name) == deceased_full_name.lower(),
    ]
    if masters_number:
        checks.append(EstateFile.masters_number == masters_number)

    query = select(EstateFile).where(
        and_(
            EstateFile.workspace_id == workspace_id,
            or_(*checks),
        )
    )
    if exclude_id:
        query = query.where(EstateFile.id != exclude_id)
    result = await db.execute(query.order_by(EstateFile.created_at.asc()))
    return list(result.scalars().all())


async def estate_response(
    db: AsyncSession,
    estate_file: EstateFile,
    duplicates: list[EstateFile] | None = None,
) -> EstateFileResponse:
    root_result = await db.execute(select(Folder).where(Folder.id == estate_file.folder_id))
    estate_folder = root_result.scalar_one()

    path: list[Folder] = []
    current: Folder | None = estate_folder
    while current:
        path.append(current)
        if not current.parent_id:
            break
        parent_result = await db.execute(select(Folder).where(Folder.id == current.parent_id))
        current = parent_result.scalar_one_or_none()
    path.reverse()

    return EstateFileResponse(
        id=str(estate_file.id),
        workspace_id=str(estate_file.workspace_id),
        folder_id=str(estate_file.folder_id),
        estate_file_no=estate_file.estate_file_no,
        deceased_first_names=estate_file.deceased_first_names,
        deceased_surname=estate_file.deceased_surname,
        deceased_full_name=estate_file.deceased_full_name,
        masters_number=estate_file.masters_number,
        folder_name=estate_file.folder_name,
        folder_path=[folder_reference(folder) for folder in path],
        scan_folders={
            key: FolderReference(**value)
            for key, value in (estate_file.scan_folders or {}).items()
        },
        digitisation_status=estate_file.digitisation_status,
        metadata=estate_file.metadata_payload or {},
        duplicate_candidates=[duplicate_reference(record) for record in (duplicates or [])],
        created_by_id=str(estate_file.created_by_id),
        updated_by_id=str(estate_file.updated_by_id) if estate_file.updated_by_id else None,
        assigned_to_id=str(estate_file.assigned_to_id) if estate_file.assigned_to_id else None,
        submitted_at=estate_file.submitted_at.isoformat() if estate_file.submitted_at else None,
        reviewed_by_id=str(estate_file.reviewed_by_id) if estate_file.reviewed_by_id else None,
        reviewed_at=estate_file.reviewed_at.isoformat() if estate_file.reviewed_at else None,
        verified_by_id=str(estate_file.verified_by_id) if estate_file.verified_by_id else None,
        verified_at=estate_file.verified_at.isoformat() if estate_file.verified_at else None,
        created_at=estate_file.created_at.isoformat(),
        updated_at=estate_file.updated_at.isoformat(),
    )


async def get_estate_file_or_404(
    db: AsyncSession,
    estate_file_id: uuid.UUID,
    user: User,
) -> EstateFile:
    result = await db.execute(select(EstateFile).where(EstateFile.id == estate_file_id))
    estate_file = result.scalar_one_or_none()
    if not estate_file:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Estate file not found")
    if not await rbac.can_access_estate_file(db, user, estate_file, "file.view"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Estate file not found")
    return estate_file


async def find_repeat_draft_save(
    db: AsyncSession,
    *,
    data: EstateFileCreate,
    full_name: str,
    user: User,
) -> EstateFile | None:
    masters_filter = (
        EstateFile.masters_number.is_(None)
        if data.masters_number is None
        else EstateFile.masters_number == data.masters_number
    )
    result = await db.execute(
        select(EstateFile)
        .where(
            and_(
                EstateFile.workspace_id == data.workspace_id,
                EstateFile.created_by_id == user.id,
                EstateFile.digitisation_status == "draft",
                EstateFile.estate_file_no == data.estate_file_no,
                func.lower(EstateFile.deceased_full_name) == full_name.lower(),
                masters_filter,
            )
        )
        .order_by(EstateFile.created_at.asc())
        .limit(1)
    )
    estate_file = result.scalar_one_or_none()
    if estate_file and await rbac.can_edit_estate_file(db, user, estate_file):
        return estate_file
    return None


@router.post("", response_model=EstateFileResponse, status_code=status.HTTP_201_CREATED)
async def create_estate_file(
    data: EstateFileCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Create digitisation metadata and the DocVault folder hierarchy for an estate file."""
    await rbac.require_permission(db, user, "file.create")
    if data.digitisation_status not in {"draft", "captured", "submitted_quality_check"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This status must be set through the estate workflow")
    if data.digitisation_status in {"captured", "submitted_quality_check"}:
        await rbac.require_permission(db, user, "file.submit_quality_check")
    workspace_result = await db.execute(
        select(Workspace).where(
            and_(
                Workspace.id == data.workspace_id,
                Workspace.is_deleted == False,  # noqa: E712
            )
        )
    )
    if not workspace_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    await require_permission(db, user, "workspace", data.workspace_id, "contributor")

    full_name = f"{data.deceased_first_names} {data.deceased_surname}".strip()
    repeat_draft = await find_repeat_draft_save(db, data=data, full_name=full_name, user=user)
    if repeat_draft:
        previous = {
            "digitisation_status": repeat_draft.digitisation_status,
            "metadata": repeat_draft.metadata_payload,
        }
        repeat_draft.deceased_first_names = data.deceased_first_names
        repeat_draft.deceased_surname = data.deceased_surname
        repeat_draft.deceased_full_name = full_name
        repeat_draft.masters_number = data.masters_number
        repeat_draft.digitisation_status = data.digitisation_status
        repeat_draft.metadata_payload = data.metadata
        repeat_draft.updated_by_id = user.id
        repeat_draft.updated_at = datetime.utcnow()
        duplicates = await duplicate_candidates(
            db,
            workspace_id=data.workspace_id,
            estate_file_no=repeat_draft.estate_file_no,
            deceased_full_name=repeat_draft.deceased_full_name,
            masters_number=repeat_draft.masters_number,
            exclude_id=repeat_draft.id,
        )
        db.add(
            models.AuditEntry(
                user_id=user.id,
                action="estate_file.update",
                resource_type="estate_file",
                resource_id=repeat_draft.id,
                metadata_={
                    "previous": previous,
                    "current": {
                        "digitisation_status": repeat_draft.digitisation_status,
                        "metadata": repeat_draft.metadata_payload,
                    },
                    "repeat_draft_save": True,
                    "duplicate_candidate_count": len(duplicates),
                },
            )
        )
        response.status_code = status.HTTP_200_OK
        await db.commit()
        await db.refresh(repeat_draft)
        return await estate_response(db, repeat_draft, duplicates)

    duplicates = await duplicate_candidates(
        db,
        workspace_id=data.workspace_id,
        estate_file_no=data.estate_file_no,
        deceased_full_name=full_name,
        masters_number=data.masters_number,
    )

    root_folder = await get_or_create_child_folder(
        db,
        workspace_id=data.workspace_id,
        parent_id=None,
        name=ROOT_FOLDER_NAME,
        user_id=user.id,
    )
    desired_folder_name = estate_folder_name(
        data.estate_file_no,
        data.deceased_first_names,
        data.deceased_surname,
    )
    folder_name = await next_available_child_name(
        db,
        workspace_id=data.workspace_id,
        parent_id=root_folder.id,
        desired_name=desired_folder_name,
    )
    estate_folder = await get_or_create_child_folder(
        db,
        workspace_id=data.workspace_id,
        parent_id=root_folder.id,
        name=folder_name,
        user_id=user.id,
    )
    scan_folders: dict[str, FolderReference] = {}
    segment_cache: dict[str, Folder] = {}
    for scan_key, segment_name in SCAN_FOLDER_SEGMENTS.items():
        folder = segment_cache.get(segment_name)
        if folder is None:
            folder = await get_or_create_child_folder(
                db,
                workspace_id=data.workspace_id,
                parent_id=estate_folder.id,
                name=segment_name,
                user_id=user.id,
            )
            segment_cache[segment_name] = folder
        scan_folders[scan_key] = folder_reference(folder)

    estate_file = EstateFile(
        workspace_id=data.workspace_id,
        folder_id=estate_folder.id,
        estate_file_no=data.estate_file_no,
        deceased_first_names=data.deceased_first_names,
        deceased_surname=data.deceased_surname,
        deceased_full_name=full_name,
        masters_number=data.masters_number,
        folder_name=estate_folder.name,
        digitisation_status=data.digitisation_status,
        metadata_payload=data.metadata,
        scan_folders={key: value.model_dump() for key, value in scan_folders.items()},
        created_by_id=user.id,
        updated_by_id=user.id,
        assigned_to_id=user.id,
        submitted_at=datetime.utcnow() if data.digitisation_status in {"captured", "submitted_quality_check"} else None,
    )
    db.add(estate_file)
    await db.flush()
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="estate_file.create",
            resource_type="estate_file",
            resource_id=estate_file.id,
            metadata_={
                "estate_file_no": estate_file.estate_file_no,
                "deceased_full_name": estate_file.deceased_full_name,
                "folder_id": str(estate_file.folder_id),
                "duplicate_candidate_count": len(duplicates),
            },
        )
    )
    await db.commit()
    await db.refresh(estate_file)
    return await estate_response(db, estate_file, duplicates)


@router.post("/{estate_file_id}/submit-quality-check", response_model=EstateFileResponse)
async def submit_for_quality_check(
    estate_file_id: uuid.UUID,
    data: WorkflowActionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Submit a draft or corrected estate file for quality check."""
    estate_file = await get_estate_file_or_404(db, estate_file_id, user)
    await rbac.require_estate_file_access(db, user, estate_file, "file.submit_quality_check")
    if estate_file.digitisation_status not in {"draft", "needs_correction", "returned_for_correction"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only draft or returned records can be submitted")

    previous_status = estate_file.digitisation_status
    estate_file.digitisation_status = "submitted_quality_check"
    estate_file.submitted_at = datetime.utcnow()
    estate_file.updated_by_id = user.id
    estate_file.updated_at = datetime.utcnow()
    await rbac.audit_event(
        db,
        user,
        "estate_file.submitted_quality_check",
        "estate_file",
        estate_file.id,
        {"previous_status": previous_status, "current_status": estate_file.digitisation_status, "remarks": data.remarks},
    )
    await db.commit()
    await db.refresh(estate_file)
    return await estate_response(db, estate_file)


@router.post("/{estate_file_id}/review", response_model=EstateFileResponse)
async def review_estate_file(
    estate_file_id: uuid.UUID,
    data: WorkflowActionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Mark an assigned submitted estate file as reviewed."""
    estate_file = await get_estate_file_or_404(db, estate_file_id, user)
    await rbac.require_estate_file_access(db, user, estate_file, "file.review")
    if estate_file.digitisation_status == "verified":
        raise HTTPException(status.HTTP_409_CONFLICT, "Verified estate files cannot be reviewed again")

    previous_status = estate_file.digitisation_status
    estate_file.digitisation_status = "reviewed"
    estate_file.reviewed_by_id = user.id
    estate_file.reviewed_at = datetime.utcnow()
    estate_file.updated_by_id = user.id
    estate_file.updated_at = datetime.utcnow()
    await rbac.audit_event(
        db,
        user,
        "estate_file.reviewed",
        "estate_file",
        estate_file.id,
        {"previous_status": previous_status, "current_status": estate_file.digitisation_status, "remarks": data.remarks},
    )
    await db.commit()
    await db.refresh(estate_file)
    return await estate_response(db, estate_file)


@router.post("/{estate_file_id}/return-correction", response_model=EstateFileResponse)
async def return_for_correction(
    estate_file_id: uuid.UUID,
    data: ReturnCorrectionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Return an estate file to the capture stage with correction remarks."""
    estate_file = await get_estate_file_or_404(db, estate_file_id, user)
    await rbac.require_estate_file_access(db, user, estate_file, "file.return_correction")
    if estate_file.digitisation_status == "verified":
        raise HTTPException(status.HTTP_409_CONFLICT, "Verified estate files cannot be returned for correction")

    previous = dict(estate_file.metadata_payload or {})
    quality = dict(previous.get("quality_check") or {})
    quality["correction_reason"] = data.reason
    quality["correction_status"] = "Returned"
    quality["returned_by_id"] = str(user.id)
    previous["quality_check"] = quality
    estate_file.metadata_payload = previous
    previous_status = estate_file.digitisation_status
    estate_file.digitisation_status = "needs_correction"
    estate_file.updated_by_id = user.id
    estate_file.updated_at = datetime.utcnow()
    await rbac.audit_event(
        db,
        user,
        "estate_file.returned_correction",
        "estate_file",
        estate_file.id,
        {"previous_status": previous_status, "current_status": estate_file.digitisation_status, "reason": data.reason},
    )
    await db.commit()
    await db.refresh(estate_file)
    return await estate_response(db, estate_file)


@router.post("/{estate_file_id}/verify", response_model=EstateFileResponse)
async def verify_estate_file(
    estate_file_id: uuid.UUID,
    data: WorkflowActionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Verify an estate file for digitisation purposes."""
    estate_file = await get_estate_file_or_404(db, estate_file_id, user)
    rbac.assert_user_can_verify(user, estate_file)
    await rbac.require_estate_file_access(db, user, estate_file, "file.verify")
    if estate_file.digitisation_status == "verified":
        raise HTTPException(status.HTTP_409_CONFLICT, "Estate file is already verified")

    previous_status = estate_file.digitisation_status
    estate_file.digitisation_status = "verified"
    estate_file.verified_by_id = user.id
    estate_file.verified_at = datetime.utcnow()
    estate_file.updated_by_id = user.id
    estate_file.updated_at = datetime.utcnow()
    metadata = dict(estate_file.metadata_payload or {})
    quality = dict(metadata.get("quality_check") or {})
    quality["verified_by_id"] = str(user.id)
    quality["verification_date"] = estate_file.verified_at.date().isoformat()
    quality["verification_remarks"] = data.remarks or ""
    metadata["quality_check"] = quality
    estate_file.metadata_payload = metadata
    await rbac.audit_event(
        db,
        user,
        "estate_file.verified",
        "estate_file",
        estate_file.id,
        {"previous_status": previous_status, "current_status": estate_file.digitisation_status, "remarks": data.remarks},
    )
    await db.commit()
    await db.refresh(estate_file)
    return await estate_response(db, estate_file)


@router.post("/{estate_file_id}/assign", response_model=EstateFileResponse)
async def assign_estate_file(
    estate_file_id: uuid.UUID,
    data: AssignEstateFileRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Assign or reassign an estate file to another active user."""
    estate_file = await get_estate_file_or_404(db, estate_file_id, user)
    await rbac.require_estate_file_access(db, user, estate_file, "file.assign")
    target_result = await db.execute(
        select(User).where(
            and_(User.id == data.assigned_to_id, User.is_active == True)  # noqa: E712
        )
    )
    if not target_result.scalar_one_or_none():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assigned user not found")

    previous_assignee = estate_file.assigned_to_id
    estate_file.assigned_to_id = data.assigned_to_id
    estate_file.updated_by_id = user.id
    estate_file.updated_at = datetime.utcnow()
    await rbac.audit_event(
        db,
        user,
        "estate_file.assigned",
        "estate_file",
        estate_file.id,
        {
            "previous_assigned_to_id": str(previous_assignee) if previous_assignee else None,
            "assigned_to_id": str(data.assigned_to_id),
            "comment": data.comment,
        },
    )
    await db.commit()
    await db.refresh(estate_file)
    return await estate_response(db, estate_file)


@router.post("/{estate_file_id}/physical-movement", response_model=EstateFileResponse)
async def update_physical_movement(
    estate_file_id: uuid.UUID,
    data: PhysicalMovementRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Update registry movement metadata for a physical estate file."""
    estate_file = await get_estate_file_or_404(db, estate_file_id, user)
    await rbac.require_estate_file_access(db, user, estate_file, "physical_file.update_movement")

    metadata = dict(estate_file.metadata_payload or {})
    previous_movement = dict(metadata.get("physical_file_movement") or {})
    movement = dict(previous_movement)
    movement["movement_status"] = data.movement_status
    movement["updated_by_id"] = str(user.id)
    movement["updated_at"] = datetime.utcnow().isoformat()
    if data.physical_file_location is not None:
        movement["physical_file_location"] = data.physical_file_location
        file_identification = dict(metadata.get("file_identification") or {})
        file_identification["physical_file_location"] = data.physical_file_location
        metadata["file_identification"] = file_identification
    if data.box_number is not None:
        movement["box_number"] = data.box_number
    if data.shelf_number is not None:
        movement["shelf_number"] = data.shelf_number
    if data.registry_room is not None:
        movement["registry_room"] = data.registry_room
    if data.comment is not None:
        movement["comment"] = data.comment
    metadata["physical_file_movement"] = movement
    estate_file.metadata_payload = metadata
    estate_file.updated_by_id = user.id
    estate_file.updated_at = datetime.utcnow()
    await rbac.audit_event(
        db,
        user,
        "physical_file.movement_updated",
        "estate_file",
        estate_file.id,
        {"previous": previous_movement, "current": movement},
    )
    await db.commit()
    await db.refresh(estate_file)
    return await estate_response(db, estate_file)


@router.get("", response_model=list[EstateFileResponse])
async def list_estate_files(
    workspace_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List estate records visible to the current user."""
    query = select(EstateFile).order_by(EstateFile.created_at.desc())
    if workspace_id:
        if not await can_perform_action(db, user, "workspace", workspace_id, "traverse"):
            await rbac.require_permission(db, user, "file.view")
        query = query.where(EstateFile.workspace_id == workspace_id)
    if q:
        pattern = f"%{q.strip().lower()}%"
        query = query.where(
            or_(
                func.lower(EstateFile.estate_file_no).like(pattern),
                func.lower(EstateFile.deceased_full_name).like(pattern),
                func.lower(EstateFile.masters_number).like(pattern),
            )
        )
    result = await db.execute(query)
    records = []
    for estate_file in result.scalars().all():
        if await rbac.can_access_estate_file(db, user, estate_file, "file.view"):
            records.append(await estate_response(db, estate_file))
            if len(records) >= limit:
                break
    return records


@router.get("/{estate_file_id}", response_model=EstateFileResponse)
async def get_estate_file(
    estate_file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Get one estate digitisation record."""
    estate_file = await get_estate_file_or_404(db, estate_file_id, user)
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="estate_file.view",
            resource_type="estate_file",
            resource_id=estate_file.id,
            metadata_={
                "estate_file_no": estate_file.estate_file_no,
                "deceased_full_name": estate_file.deceased_full_name,
            },
        )
    )
    await db.commit()
    return await estate_response(db, estate_file)


@router.patch("/{estate_file_id}", response_model=EstateFileResponse)
async def update_estate_file(
    estate_file_id: uuid.UUID,
    data: EstateFileUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """Update captured estate metadata while keeping the primary folder association stable."""
    result = await db.execute(select(EstateFile).where(EstateFile.id == estate_file_id))
    estate_file = result.scalar_one_or_none()
    if not estate_file:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Estate file not found")
    await rbac.require_estate_file_edit(db, user, estate_file)
    previous = {
        "estate_file_no": estate_file.estate_file_no,
        "deceased_full_name": estate_file.deceased_full_name,
        "masters_number": estate_file.masters_number,
        "digitisation_status": estate_file.digitisation_status,
        "metadata": estate_file.metadata_payload,
    }

    if data.estate_file_no is not None:
        estate_file.estate_file_no = data.estate_file_no
    if data.deceased_first_names is not None:
        estate_file.deceased_first_names = data.deceased_first_names
    if data.deceased_surname is not None:
        estate_file.deceased_surname = data.deceased_surname
    estate_file.deceased_full_name = f"{estate_file.deceased_first_names} {estate_file.deceased_surname}".strip()
    if data.masters_number is not None:
        estate_file.masters_number = data.masters_number
    if data.digitisation_status is not None:
        estate_file.digitisation_status = data.digitisation_status
    if data.metadata is not None:
        estate_file.metadata_payload = data.metadata
    estate_file.updated_by_id = user.id
    estate_file.updated_at = datetime.utcnow()

    duplicates = await duplicate_candidates(
        db,
        workspace_id=estate_file.workspace_id,
        estate_file_no=estate_file.estate_file_no,
        deceased_full_name=estate_file.deceased_full_name,
        masters_number=estate_file.masters_number,
        exclude_id=estate_file.id,
    )
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="estate_file.update",
            resource_type="estate_file",
            resource_id=estate_file.id,
            metadata_={
                "previous": previous,
                "current": {
                    "estate_file_no": estate_file.estate_file_no,
                    "deceased_full_name": estate_file.deceased_full_name,
                    "masters_number": estate_file.masters_number,
                    "digitisation_status": estate_file.digitisation_status,
                    "metadata": estate_file.metadata_payload,
                },
                "duplicate_candidate_count": len(duplicates),
            },
        )
    )
    await db.commit()
    await db.refresh(estate_file)
    return await estate_response(db, estate_file, duplicates)
