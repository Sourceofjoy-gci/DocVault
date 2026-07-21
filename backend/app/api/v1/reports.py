"""Administrative reporting endpoints."""

import csv
import io
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, get_db, require_records_administrator
import app.models as models
from app.services import rbac

router = APIRouter(prefix="/reports", tags=["reports"])


ESTATE_STATUS_LABELS = {
    "draft": "In Capture",
    "captured": "Sent for Verification",
    "submitted_quality_check": "Awaiting Quality Check",
    "reviewed": "Reviewed",
    "verified": "Verified",
    "needs_correction": "Needs Correction",
    "returned_for_correction": "Needs Correction",
}

SCAN_QUALITY_LABELS = {
    "clear": "Good",
    "good": "Good",
    "fair": "Acceptable",
    "acceptable": "Acceptable",
    "poor": "Poor",
    "unreadable": "Unreadable",
    "rescan_required": "Re-scan Required",
}

HIGH_RISK_SCAN_QUALITIES = {"poor", "unreadable", "rescan_required", "re-scan required"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def text_value(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def lower_value(value: Any) -> str:
    return text_value(value).lower()


def title_value(value: Any) -> str:
    value = text_value(value)
    return value.replace("_", " ").replace("-", " ").title() if value else "-"


def iso_date(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.isoformat()
    value = text_value(value)
    return value or None


def days_between(start: datetime | None, end: datetime | None = None) -> int:
    if not start:
        return 0
    end = end or utc_now()
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return max((end - start).days, 0)


def metadata_for(estate_file) -> dict[str, Any]:
    return as_dict(getattr(estate_file, "metadata_payload", None))


def identification_for(estate_file) -> dict[str, Any]:
    return as_dict(metadata_for(estate_file).get("file_identification"))


def quality_for(estate_file) -> dict[str, Any]:
    return as_dict(metadata_for(estate_file).get("quality_check"))


def scanned_attachments_for(estate_file) -> list[dict[str, Any]]:
    return [as_dict(item) for item in as_list(metadata_for(estate_file).get("scanned_attachments"))]


def document_index_for(estate_file) -> list[dict[str, Any]]:
    return [as_dict(item) for item in as_list(metadata_for(estate_file).get("document_index"))]


def beneficiaries_for(estate_file) -> list[dict[str, Any]]:
    return [as_dict(item) for item in as_list(metadata_for(estate_file).get("beneficiary_register"))]


def scan_folder_ids(estate_file) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    for value in as_dict(getattr(estate_file, "scan_folders", None)).values():
        folder_id = as_dict(value).get("id")
        if not folder_id:
            continue
        try:
            ids.add(uuid.UUID(str(folder_id)))
        except ValueError:
            continue
    return ids


def cover_folder_ids(estate_file) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    scan_folders = as_dict(getattr(estate_file, "scan_folders", None))
    for key in ("file_cover", "beneficiary_sheet", "folio_register"):
        folder_id = as_dict(scan_folders.get(key)).get("id")
        if not folder_id:
            continue
        try:
            ids.add(uuid.UUID(str(folder_id)))
        except ValueError:
            continue
    return ids


def estate_of_late(estate_file) -> str:
    identification = identification_for(estate_file)
    return text_value(identification.get("estate_of_late")) or text_value(getattr(estate_file, "deceased_full_name", ""))


def physical_location(estate_file) -> str:
    identification = identification_for(estate_file)
    return text_value(identification.get("physical_file_location"))


def region_or_office(estate_file) -> str:
    return text_value(identification_for(estate_file).get("region_office"))


def quality_scan_status(estate_file) -> str:
    quality = quality_for(estate_file)
    if lower_value(quality.get("rescan_required")) == "yes":
        return "Re-scan Required"
    qualities = [lower_value(scan.get("scan_quality")) for scan in scanned_attachments_for(estate_file)]
    if any(item in HIGH_RISK_SCAN_QUALITIES for item in qualities):
        return "Poor"
    if any(item in {"fair", "acceptable"} for item in qualities):
        return "Acceptable"
    if qualities or lower_value(quality.get("all_available_documents_scanned")) == "yes":
        return "Good"
    return "Unknown"


def verification_status(estate_file) -> str:
    status = lower_value(getattr(estate_file, "digitisation_status", ""))
    quality = quality_for(estate_file)
    if status == "verified" or text_value(quality.get("verification_date")):
        return "Verified"
    if status in {"needs_correction", "returned_for_correction"}:
        return "Returned"
    if status in {"captured", "submitted_quality_check", "reviewed"}:
        return "Awaiting"
    return "Not Sent"


def quality_check_status(estate_file) -> str:
    status = lower_value(getattr(estate_file, "digitisation_status", ""))
    if lower_value(quality_for(estate_file).get("rescan_required")) == "yes":
        return "Re-scan Required"
    if status in {"needs_correction", "returned_for_correction"}:
        return "Returned for Correction"
    if status == "verified":
        return "Passed"
    if status in {"captured", "submitted_quality_check", "reviewed"}:
        return "Awaiting Quality Check"
    return "In Capture"


def action_required(estate_file) -> str:
    status = lower_value(getattr(estate_file, "digitisation_status", ""))
    scan_status = quality_scan_status(estate_file)
    quality = quality_for(estate_file)
    if status in {"needs_correction", "returned_for_correction"}:
        return "Correct capture or scan issues and resubmit"
    if scan_status in {"Poor", "Unreadable", "Re-scan Required"}:
        return "Review scan quality and re-scan where required"
    if not text_value(getattr(estate_file, "masters_number", None)):
        return "Capture missing Master's number"
    if lower_value(quality.get("file_cover_captured")) != "yes":
        return "Upload or confirm scanned file cover"
    if status == "draft":
        return "Complete capture sections"
    if status in {"captured", "submitted_quality_check", "reviewed"}:
        return "Complete quality check and verification"
    if status == "verified":
        return "No action required"
    return "Review file"


def mandatory_field_issues(estate_file) -> list[str]:
    issues: list[str] = []
    if not text_value(getattr(estate_file, "estate_file_no", None)):
        issues.append("Estate File No.")
    if not text_value(getattr(estate_file, "masters_number", None)):
        issues.append("Master's Number")
    if not estate_of_late(estate_file):
        issues.append("Estate of the Late")
    if not physical_location(estate_file):
        issues.append("Physical File Location")
    return issues


def count_uploaded_files_for_estate(estate_file, upload_counts: dict[uuid.UUID, int]) -> int:
    return sum(upload_counts.get(folder_id, 0) for folder_id in scan_folder_ids(estate_file))


def count_cover_uploads_for_estate(estate_file, upload_counts: dict[uuid.UUID, int]) -> int:
    return sum(upload_counts.get(folder_id, 0) for folder_id in cover_folder_ids(estate_file))


def has_scanned_cover(estate_file, upload_counts: dict[uuid.UUID, int]) -> bool:
    if lower_value(quality_for(estate_file).get("file_cover_captured")) == "yes":
        return True
    if count_cover_uploads_for_estate(estate_file, upload_counts) > 0:
        return True
    return any(lower_value(scan.get("scan_type")) in {"file_cover", "cover"} for scan in scanned_attachments_for(estate_file))


async def estate_report_scope(db: AsyncSession, user) -> list[Any]:
    await rbac.require_permission(db, user, "reports.view")
    query = select(models.EstateFile).order_by(models.EstateFile.created_at.desc())
    roles = await rbac.effective_role_slugs(db, user)
    if roles & rbac.ALL_RECORD_ROLES:
        pass
    elif roles & rbac.ASSIGNED_RECORD_ROLES:
        query = query.where(models.EstateFile.assigned_to_id == user.id)
    elif roles & rbac.OWN_OR_ASSIGNED_RECORD_ROLES:
        query = query.where(
            or_(
                models.EstateFile.created_by_id == user.id,
                models.EstateFile.updated_by_id == user.id,
                models.EstateFile.assigned_to_id == user.id,
            )
        )
    else:
        query = query.where(models.EstateFile.id == None)  # noqa: E711
    result = await db.execute(query)
    return list(result.scalars().all())


async def estate_upload_counts(db: AsyncSession, estate_files: list[Any]) -> dict[uuid.UUID, int]:
    folder_ids: set[uuid.UUID] = set()
    for estate_file in estate_files:
        folder_ids.update(scan_folder_ids(estate_file))
    if not folder_ids:
        return {}
    result = await db.execute(
        select(models.FileRecord.folder_id, func.count(models.FileRecord.id))
        .where(
            and_(
                models.FileRecord.folder_id.in_(folder_ids),
                models.FileRecord.is_deleted == False,  # noqa: E712
            )
        )
        .group_by(models.FileRecord.folder_id)
    )
    return {folder_id: int(count or 0) for folder_id, count in result.all()}


async def estate_user_map(db: AsyncSession, estate_files: list[Any]) -> dict[str, dict[str, str]]:
    user_ids = {item.created_by_id for item in estate_files if getattr(item, "created_by_id", None)}
    user_ids.update(item.updated_by_id for item in estate_files if getattr(item, "updated_by_id", None))
    if not user_ids:
        return {}
    result = await db.execute(select(models.User).where(models.User.id.in_(user_ids)))
    users = result.scalars().all()
    return {
        str(user.id): {
            "id": str(user.id),
            "name": text_value(getattr(user, "display_name", "")) or text_value(getattr(user, "email", "")),
            "email": text_value(getattr(user, "email", "")),
            "role": text_value(getattr(user, "role", "")),
        }
        for user in users
    }


def duplicate_identifier_sets(estate_files: list[Any]) -> tuple[set[str], set[str]]:
    estate_counts = Counter(lower_value(item.estate_file_no) for item in estate_files if text_value(item.estate_file_no))
    master_counts = Counter(lower_value(item.masters_number) for item in estate_files if text_value(item.masters_number))
    return (
        {key for key, count in estate_counts.items() if count > 1},
        {key for key, count in master_counts.items() if count > 1},
    )


def duplicate_warning(estate_file, duplicate_estate_numbers: set[str], duplicate_master_numbers: set[str]) -> bool:
    return lower_value(estate_file.estate_file_no) in duplicate_estate_numbers or (
        bool(text_value(estate_file.masters_number)) and lower_value(estate_file.masters_number) in duplicate_master_numbers
    )


def file_status_row(
    estate_file,
    upload_counts: dict[uuid.UUID, int],
    duplicate_estate_numbers: set[str],
    duplicate_master_numbers: set[str],
    users: dict[str, dict[str, str]],
) -> dict[str, Any]:
    user = users.get(str(getattr(estate_file, "updated_by_id", "") or getattr(estate_file, "created_by_id", "")), {})
    documents_uploaded = count_uploaded_files_for_estate(estate_file, upload_counts) or len(scanned_attachments_for(estate_file))
    scan_quality = quality_scan_status(estate_file)
    return {
        "id": str(estate_file.id),
        "estate_file_no": estate_file.estate_file_no,
        "masters_number": estate_file.masters_number,
        "estate_of_late": estate_of_late(estate_file),
        "region_or_office": region_or_office(estate_file),
        "physical_file_location": physical_location(estate_file),
        "assigned_officer": user.get("name") or "Unassigned",
        "date_received_for_digitisation": iso_date(estate_file.created_at),
        "capture_status": ESTATE_STATUS_LABELS.get(lower_value(estate_file.digitisation_status), title_value(estate_file.digitisation_status)),
        "digitisation_status": lower_value(estate_file.digitisation_status),
        "verification_status": verification_status(estate_file),
        "documents_uploaded": documents_uploaded,
        "scan_quality": scan_quality,
        "last_updated_date": iso_date(estate_file.updated_at),
        "current_action_required": action_required(estate_file),
        "action_required": action_required(estate_file),
        "missing_key_metadata": len(mandatory_field_issues(estate_file)) > 0,
        "missing_documents": documents_uploaded == 0,
        "poor_scan_quality": scan_quality in {"Poor", "Unreadable", "Re-scan Required"},
        "duplicate_file_warning": duplicate_warning(estate_file, duplicate_estate_numbers, duplicate_master_numbers),
    }


def apply_estate_filters(rows: list[dict[str, Any]], params: dict[str, Any]) -> list[dict[str, Any]]:
    filtered = rows
    q = lower_value(params.get("q"))
    if q:
        filtered = [
            row for row in filtered
            if q in lower_value(row.get("estate_file_no"))
            or q in lower_value(row.get("masters_number"))
            or q in lower_value(row.get("estate_of_late"))
        ]
    date_from = text_value(params.get("date_from"))
    if date_from:
        filtered = [
            row for row in filtered
            if text_value(row.get("date_received_for_digitisation"))[:10] >= date_from
        ]
    date_to = text_value(params.get("date_to"))
    if date_to:
        filtered = [
            row for row in filtered
            if text_value(row.get("date_received_for_digitisation"))[:10] <= date_to
        ]
    for key, row_key in (
        ("region", "region_or_office"),
        ("office", "region_or_office"),
        ("assigned_officer", "assigned_officer"),
        ("digitisation_status", "digitisation_status"),
        ("verification_status", "verification_status"),
        ("physical_file_location", "physical_file_location"),
        ("scan_quality", "scan_quality"),
    ):
        value = lower_value(params.get(key))
        if value:
            filtered = [row for row in filtered if value in lower_value(row.get(row_key))]
    if params.get("missing_documents"):
        filtered = [row for row in filtered if row.get("missing_documents")]
    if params.get("duplicate_warnings"):
        filtered = [row for row in filtered if row.get("duplicate_file_warning")]
    return filtered


async def build_file_status_rows(db: AsyncSession, user) -> tuple[list[dict[str, Any]], list[Any], dict[uuid.UUID, int]]:
    estate_files = await estate_report_scope(db, user)
    upload_counts = await estate_upload_counts(db, estate_files)
    users = await estate_user_map(db, estate_files)
    duplicate_estate_numbers, duplicate_master_numbers = duplicate_identifier_sets(estate_files)
    rows = [
        file_status_row(estate_file, upload_counts, duplicate_estate_numbers, duplicate_master_numbers, users)
        for estate_file in estate_files
    ]
    return rows, estate_files, upload_counts


def summary_response(items: list[dict[str, Any]], summary: dict[str, Any]) -> dict[str, Any]:
    return {"summary": summary, "items": items, "total": len(items)}


async def usage_metrics(db: AsyncSession) -> dict:
    file_result = await db.execute(
        select(func.coalesce(func.sum(models.FileRecord.size_bytes), 0), func.count(models.FileRecord.id)).where(
            models.FileRecord.is_deleted == False  # noqa: E712
        )
    )
    storage_bytes, file_count = file_result.one()
    workspace_count = await scalar_count(db, models.Workspace)
    users = (await db.execute(select(models.User))).scalars().all()
    return {
        "user_count": len(users),
        "active_user_count": sum(1 for user in users if user.is_active),
        "workspace_count": workspace_count,
        "file_count": int(file_count or 0),
        "storage_bytes": int(storage_bytes or 0),
    }


async def scalar_count(db: AsyncSession, model) -> int:
    result = await db.execute(select(func.count(model.id)))
    return int(result.scalar_one() or 0)


@router.get("/usage")
async def usage_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    return await usage_metrics(db)


@router.get("/sharing")
async def sharing_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    result = await db.execute(
        select(func.count(models.ResourcePermission.id), func.count(func.distinct(models.ResourcePermission.resource_id))).where(
            models.ResourcePermission.resource_type == "file"
        )
    )
    grant_count, shared_file_count = result.one()
    return {
        "share_grant_count": int(grant_count or 0),
        "shared_file_count": int(shared_file_count or 0),
    }


@router.get("/audit")
async def audit_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    total = await scalar_count(db, models.AuditEntry)
    action_result = await db.execute(select(models.AuditEntry.action, func.count(models.AuditEntry.id)).group_by(models.AuditEntry.action))
    return {
        "total_events": total,
        "events_by_action": {action: int(count) for action, count in action_result.all()},
    }


@router.get("/retention")
async def retention_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    active_holds = await db.execute(
        select(func.count(models.LegalHold.id)).where(models.LegalHold.released_at.is_(None))
    )
    disposition_result = await db.execute(
        select(func.count(models.DispositionRecord.id)).where(models.DispositionRecord.status.in_(("queued", "approved")))
    )
    return {
        "retention_category_count": await scalar_count(db, models.RetentionCategory),
        "active_legal_hold_count": int(active_holds.scalar_one() or 0),
        "open_disposition_count": int(disposition_result.scalar_one() or 0),
    }


@router.get("/search")
async def search_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    jobs_by_status = await db.execute(select(models.IndexingJob.status, func.count(models.IndexingJob.id)).group_by(models.IndexingJob.status))
    return {
        "saved_search_count": await scalar_count(db, models.SavedSearch),
        "indexing_jobs_by_status": {status: int(count) for status, count in jobs_by_status.all()},
    }


@router.get("/storage")
async def storage_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    result = await db.execute(
        select(
            models.Workspace.id,
            models.Workspace.name,
            func.coalesce(func.sum(models.FileRecord.size_bytes), 0),
            func.count(models.FileRecord.id),
        )
        .outerjoin(models.Folder, models.Folder.workspace_id == models.Workspace.id)
        .outerjoin(
            models.FileRecord,
            and_(models.FileRecord.folder_id == models.Folder.id, models.FileRecord.is_deleted == False),  # noqa: E712
        )
        .group_by(models.Workspace.id, models.Workspace.name)
        .order_by(models.Workspace.name)
    )
    return {
        "workspaces": [
            {
                "workspace_id": str(workspace_id),
                "workspace_name": name,
                "storage_bytes": int(storage_bytes or 0),
                "file_count": int(file_count or 0),
            }
            for workspace_id, name, storage_bytes, file_count in result.all()
        ]
    }


@router.get("/user-activity")
async def user_activity_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    users = (await db.execute(select(models.User).order_by(models.User.email))).scalars().all()
    items = []
    for item in users:
        upload_count = await db.execute(
            select(func.count(models.FileRecord.id)).where(models.FileRecord.uploaded_by == item.id)
        )
        audit_count = await db.execute(
            select(func.count(models.AuditEntry.id)).where(models.AuditEntry.user_id == item.id)
        )
        comment_count = await db.execute(
            select(func.count(models.Comment.id)).where(models.Comment.author_id == item.id)
        )
        items.append(
            {
                "user_id": str(item.id),
                "email": item.email,
                "uploaded_files": int(upload_count.scalar_one() or 0),
                "audit_events": int(audit_count.scalar_one() or 0),
                "comments": int(comment_count.scalar_one() or 0),
            }
        )
    return {"users": items}


@router.get("/estate/dashboard")
async def estate_digitisation_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, upload_counts = await build_file_status_rows(db, user)
    total = len(rows)
    statuses = Counter(row["digitisation_status"] for row in rows)
    scan_quality_counts = Counter(row["scan_quality"] for row in rows)
    verification_counts = Counter(row["verification_status"] for row in rows)
    completed_rows = [row for row in rows if row["digitisation_status"] == "verified"]
    days = max((days_between(min((item.created_at for item in estate_files), default=None)) + 1), 1) if estate_files else 1
    cards = {
        "total_files_registered": total,
        "files_not_yet_started": statuses.get("draft", 0),
        "files_currently_being_captured": statuses.get("draft", 0),
        "files_with_scanned_covers_uploaded": sum(1 for item in estate_files if has_scanned_cover(item, upload_counts)),
        "files_awaiting_quality_check": sum(1 for item in estate_files if quality_check_status(item) == "Awaiting Quality Check"),
        "files_sent_for_verification": verification_counts.get("Awaiting", 0),
        "files_verified": statuses.get("verified", 0),
        "files_requiring_correction": statuses.get("needs_correction", 0),
        "files_completed": len(completed_rows),
        "files_with_missing_key_metadata": sum(1 for row in rows if row["missing_key_metadata"]),
        "files_with_poor_scan_quality": sum(1 for row in rows if row["poor_scan_quality"]),
        "files_with_duplicate_file_number_warnings": sum(1 for row in rows if row["duplicate_file_warning"]),
    }
    completion_by_day = Counter((row["last_updated_date"] or "")[:10] for row in completed_rows)
    return {
        "cards": cards,
        "status_distribution": [
            {"status": ESTATE_STATUS_LABELS.get(status, title_value(status)), "count": count}
            for status, count in sorted(statuses.items())
        ],
        "scan_quality": [
            {"quality": quality, "count": count}
            for quality, count in sorted(scan_quality_counts.items())
        ],
        "verification_aging": [
            {"status": status, "count": count}
            for status, count in sorted(verification_counts.items())
        ],
        "completion_trend": [
            {"date": date, "completed_files": count}
            for date, count in sorted(completion_by_day.items())
            if date
        ],
        "supervisor_metrics": {
            "files_completed_this_period": len(completed_rows),
            "verification_overdue": sum(
                1 for item in estate_files
                if verification_status(item) == "Awaiting" and days_between(item.updated_at) > 3
            ),
            "average_files_captured_per_day": round(total / days, 2),
            "average_documents_scanned_per_day": round(sum(row["documents_uploaded"] for row in rows) / days, 2),
            "correction_rate": round((statuses.get("needs_correction", 0) / total) * 100, 2) if total else 0,
            "rescan_rate": round(
                (sum(1 for row in rows if row["scan_quality"] == "Re-scan Required") / total) * 100,
                2,
            ) if total else 0,
        },
    }


@router.get("/estate/file-status")
async def estate_file_status_report(
    q: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    region: str | None = Query(default=None),
    office: str | None = Query(default=None),
    assigned_officer: str | None = Query(default=None),
    digitisation_status: str | None = Query(default=None),
    verification_status_: str | None = Query(default=None, alias="verification_status"),
    physical_file_location: str | None = Query(default=None),
    scan_quality: str | None = Query(default=None),
    missing_documents: bool = Query(default=False),
    duplicate_warnings: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, _, _ = await build_file_status_rows(db, user)
    filtered = apply_estate_filters(
        rows,
        {
            "q": q,
            "date_from": date_from,
            "date_to": date_to,
            "region": region,
            "office": office,
            "assigned_officer": assigned_officer,
            "digitisation_status": digitisation_status,
            "verification_status": verification_status_,
            "physical_file_location": physical_file_location,
            "scan_quality": scan_quality,
            "missing_documents": missing_documents,
            "duplicate_warnings": duplicate_warnings,
        },
    )
    return {"items": filtered, "total": len(filtered)}


@router.get("/estate/scanned-documents")
async def estate_scanned_documents_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, upload_counts = await build_file_status_rows(db, user)
    by_file = {row["id"]: row for row in rows}
    items: list[dict[str, Any]] = []
    files_marked_for_rescan = set()
    for estate_file in estate_files:
        file_row = by_file[str(estate_file.id)]
        quality = quality_for(estate_file)
        if lower_value(quality.get("rescan_required")) == "yes":
            files_marked_for_rescan.add(str(estate_file.id))
        for scan in scanned_attachments_for(estate_file):
            scan_quality = SCAN_QUALITY_LABELS.get(lower_value(scan.get("scan_quality")), title_value(scan.get("scan_quality")))
            rescan_required = scan_quality in {"Poor", "Unreadable", "Re-scan Required"} or lower_value(quality.get("rescan_required")) == "yes"
            items.append(
                {
                    "estate_file_id": str(estate_file.id),
                    "estate_file_no": file_row["estate_file_no"],
                    "masters_number": file_row["masters_number"],
                    "document_type": title_value(scan.get("scan_type")),
                    "folio_no": text_value(scan.get("folio_no")),
                    "file_name": text_value(scan.get("file_name")),
                    "scan_date": text_value(scan.get("scan_date")),
                    "scanned_by": text_value(quality.get("digitised_by")) or file_row["assigned_officer"],
                    "scan_quality": scan_quality,
                    "rescan_required": rescan_required,
                    "missing_classification": not text_value(scan.get("scan_type")),
                    "duplicate_uploaded_scan": False,
                    "remarks": text_value(scan.get("remarks")),
                }
            )
    summary = {
        "total_scanned_documents": len(items),
        "files_with_no_scanned_file_cover": sum(1 for item in estate_files if not has_scanned_cover(item, upload_counts)),
        "files_with_scanned_file_cover_only": sum(1 for row in rows if row["documents_uploaded"] == 1),
        "files_with_supporting_documents_uploaded": sum(1 for row in rows if row["documents_uploaded"] > 1),
        "files_with_unreadable_scans": sum(1 for item in items if item["scan_quality"] in {"Poor", "Unreadable"}),
        "files_marked_for_rescan": len(files_marked_for_rescan),
        "files_with_missing_scan_classification": sum(1 for item in items if item["missing_classification"]),
        "files_with_documents_not_linked_to_folio_numbers": sum(1 for item in items if not item["folio_no"]),
        "files_with_duplicate_uploaded_scans": 0,
    }
    return summary_response(items, summary)


@router.get("/estate/document-index")
async def estate_document_index_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, _ = await build_file_status_rows(db, user)
    by_file = {row["id"]: row for row in rows}
    items = []
    missing_scan_total = 0
    scanned_missing_folio_total = 0
    unclear_total = 0
    for estate_file in estate_files:
        file_row = by_file[str(estate_file.id)]
        index_rows = document_index_for(estate_file)
        scans = scanned_attachments_for(estate_file)
        missing_scans = [
            text_value(item.get("folio_no"))
            for item in index_rows
            if text_value(item.get("folio_no")) and not text_value(item.get("linked_scanned_document"))
        ]
        scans_missing_folio = [
            text_value(scan.get("file_name"))
            for scan in scans
            if not text_value(scan.get("folio_no"))
        ]
        unclear_entries = [
            item for item in index_rows
            if "unclear" in lower_value(item.get("remarks")) or not text_value(item.get("description_of_document"))
        ]
        missing_scan_total += len(missing_scans)
        scanned_missing_folio_total += len(scans_missing_folio)
        unclear_total += len(unclear_entries)
        items.append(
            {
                "estate_file_id": str(estate_file.id),
                "estate_file_no": file_row["estate_file_no"],
                "masters_number": file_row["masters_number"],
                "number_of_folio_entries_captured": len(index_rows),
                "folio_numbers_missing_scanned_documents": missing_scans,
                "scanned_documents_missing_folio_numbers": scans_missing_folio,
                "document_descriptions_captured": "Complete" if all(text_value(item.get("description_of_document")) for item in index_rows) and index_rows else "Partial",
                "signature_and_date_captured": "Yes" if all(text_value(item.get("signature_and_date")) for item in index_rows) and index_rows else "Partial",
                "unclear_entries": len(unclear_entries),
                "remarks": "; ".join(text_value(item.get("remarks")) for item in index_rows if text_value(item.get("remarks"))),
            }
        )
    summary = {
        "files_with_document_index_captured": sum(1 for item in items if item["number_of_folio_entries_captured"] > 0),
        "files_without_document_index_captured": sum(1 for item in items if item["number_of_folio_entries_captured"] == 0),
        "total_folio_entries_captured": sum(item["number_of_folio_entries_captured"] for item in items),
        "folio_numbers_missing_scanned_documents": missing_scan_total,
        "scanned_documents_missing_folio_numbers": scanned_missing_folio_total,
        "entries_with_unclear_descriptions": unclear_total,
    }
    return summary_response(items, summary)


@router.get("/estate/beneficiary-register")
async def estate_beneficiary_register_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    status_rows, estate_files, _ = await build_file_status_rows(db, user)
    by_file = {row["id"]: row for row in status_rows}
    items = []
    incomplete_total = 0
    unclear_total = 0
    for estate_file in estate_files:
        file_row = by_file[str(estate_file.id)]
        beneficiaries = beneficiaries_for(estate_file)
        incomplete_rows = [
            row for row in beneficiaries
            if not text_value(row.get("name_of_beneficiary")) or not text_value(row.get("book_no")) or not text_value(row.get("folio_no"))
        ]
        unclear_rows = [row for row in beneficiaries if "unclear" in lower_value(row.get("remarks"))]
        incomplete_total += len(incomplete_rows)
        unclear_total += len(unclear_rows)
        items.append(
            {
                "estate_file_id": str(estate_file.id),
                "estate_file_no": file_row["estate_file_no"],
                "estate_of_late": file_row["estate_of_late"],
                "beneficiary_entries_captured": len(beneficiaries),
                "beneficiary_names_captured": "Yes" if beneficiaries and all(text_value(row.get("name_of_beneficiary")) for row in beneficiaries) else "Partial",
                "book_no": ", ".join(text_value(row.get("book_no")) for row in beneficiaries if text_value(row.get("book_no"))),
                "folio_no": ", ".join(text_value(row.get("folio_no")) for row in beneficiaries if text_value(row.get("folio_no"))),
                "balance_to_date": ", ".join(text_value(row.get("balance_to_date")) for row in beneficiaries if text_value(row.get("balance_to_date"))),
                "rows_with_incomplete_data": len(incomplete_rows),
                "remarks_for_unclear_handwriting": "; ".join(text_value(row.get("remarks")) for row in unclear_rows),
            }
        )
    summary = {
        "files_with_beneficiary_register_captured": sum(1 for item in items if item["beneficiary_entries_captured"] > 0),
        "files_without_beneficiary_register_captured": sum(1 for item in items if item["beneficiary_entries_captured"] == 0),
        "total_beneficiary_rows_captured": sum(item["beneficiary_entries_captured"] for item in items),
        "rows_with_incomplete_data": incomplete_total,
        "rows_with_unclear_handwriting_remarks": unclear_total,
    }
    return summary_response(items, summary)


@router.get("/estate/quality-check")
async def estate_quality_check_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, _ = await build_file_status_rows(db, user)
    by_file = {row["id"]: row for row in rows}
    items = []
    for estate_file in estate_files:
        file_row = by_file[str(estate_file.id)]
        quality = quality_for(estate_file)
        status = quality_check_status(estate_file)
        items.append(
            {
                "estate_file_id": str(estate_file.id),
                "estate_file_no": file_row["estate_file_no"],
                "masters_number": file_row["masters_number"],
                "estate_of_late": file_row["estate_of_late"],
                "quality_check_status": status,
                "checked_by": text_value(quality.get("digitised_by")) or file_row["assigned_officer"],
                "check_date": text_value(quality.get("digitisation_date")),
                "missing_mandatory_fields": len(mandatory_field_issues(estate_file)),
                "scan_quality_result": file_row["scan_quality"],
                "unclear_handwriting_remarks": any("unclear" in lower_value(row.get("remarks")) for row in beneficiaries_for(estate_file) + document_index_for(estate_file)),
                "correction_reason": text_value(quality.get("quality_control_remarks")),
                "correction_status": "In Progress" if file_row["digitisation_status"] == "needs_correction" else "Closed",
                "action_required": file_row["action_required"],
            }
        )
    summary = {
        "files_awaiting_quality_check": sum(1 for item in items if item["quality_check_status"] == "Awaiting Quality Check"),
        "files_checked_and_passed": sum(1 for item in items if item["quality_check_status"] == "Passed"),
        "files_returned_for_correction": sum(1 for item in items if item["quality_check_status"] == "Returned for Correction"),
        "files_requiring_rescan": sum(1 for item in items if item["quality_check_status"] == "Re-scan Required"),
        "files_with_unclear_handwriting_remarks": sum(1 for item in items if item["unclear_handwriting_remarks"]),
        "files_with_missing_mandatory_fields": sum(1 for item in items if item["missing_mandatory_fields"] > 0),
    }
    return summary_response(items, summary)


@router.get("/estate/verification")
async def estate_verification_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, _ = await build_file_status_rows(db, user)
    by_file = {row["id"]: row for row in rows}
    items = []
    for estate_file in estate_files:
        file_row = by_file[str(estate_file.id)]
        quality = quality_for(estate_file)
        status = verification_status(estate_file)
        items.append(
            {
                "estate_file_id": str(estate_file.id),
                "estate_file_no": file_row["estate_file_no"],
                "masters_number": file_row["masters_number"],
                "estate_of_late": file_row["estate_of_late"],
                "verification_status": status,
                "sent_for_verification_date": iso_date(estate_file.updated_at) if lower_value(estate_file.digitisation_status) in {"captured", "verified"} else None,
                "verified_by": text_value(quality.get("verified_by")),
                "verification_date": text_value(quality.get("verification_date")),
                "correction_reason": text_value(quality.get("quality_control_remarks")),
                "correction_status": "In Progress" if status == "Returned" else "Closed",
                "mandatory_field_issues": len(mandatory_field_issues(estate_file)),
                "scan_issues": 1 if file_row["poor_scan_quality"] else 0,
                "action_required": file_row["action_required"],
            }
        )
    summary = {
        "files_sent_for_verification": sum(1 for item in items if item["verification_status"] in {"Awaiting", "Verified", "Returned"}),
        "files_awaiting_verification": sum(1 for item in items if item["verification_status"] == "Awaiting"),
        "files_verified": sum(1 for item in items if item["verification_status"] == "Verified"),
        "files_returned_for_correction": sum(1 for item in items if item["verification_status"] == "Returned"),
        "files_verification_overdue": sum(1 for estate_file in estate_files if verification_status(estate_file) == "Awaiting" and days_between(estate_file.updated_at) > 3),
    }
    return summary_response(items, summary)


@router.get("/estate/officer-productivity")
async def estate_officer_productivity_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, _ = await build_file_status_rows(db, user)
    users = await estate_user_map(db, estate_files)
    grouped: dict[str, dict[str, Any]] = {}
    for estate_file, row in zip(estate_files, rows, strict=False):
        user_id = str(getattr(estate_file, "updated_by_id", "") or getattr(estate_file, "created_by_id", ""))
        user_info = users.get(user_id, {"name": "Unassigned", "role": ""})
        bucket = grouped.setdefault(
            user_id,
            {
                "officer_id": user_id,
                "officer_name": user_info.get("name") or "Unassigned",
                "role": user_info.get("role") or "Digitisation",
                "office_or_region": row["region_or_office"],
                "files_captured": 0,
                "files_scanned": 0,
                "files_verified": 0,
                "files_returned_for_correction": 0,
                "outstanding_assigned_files": 0,
                "last_activity_date": row["last_updated_date"],
            },
        )
        bucket["files_captured"] += 1
        bucket["files_scanned"] += row["documents_uploaded"]
        bucket["files_verified"] += 1 if row["digitisation_status"] == "verified" else 0
        bucket["files_returned_for_correction"] += 1 if row["digitisation_status"] == "needs_correction" else 0
        bucket["outstanding_assigned_files"] += 1 if row["digitisation_status"] != "verified" else 0
        bucket["last_activity_date"] = max(bucket["last_activity_date"] or "", row["last_updated_date"] or "")
    items = []
    for item in grouped.values():
        days = max(1, len({(row["last_updated_date"] or "")[:10] for row in rows if row["last_updated_date"]}))
        submitted = item["files_captured"] or 1
        items.append(
            {
                **item,
                "average_files_captured_per_day": round(item["files_captured"] / days, 2),
                "average_documents_scanned_per_day": round(item["files_scanned"] / days, 2),
                "rework_rate": round((item["files_returned_for_correction"] / submitted) * 100, 2),
            }
        )
    return summary_response(
        items,
        {
            "officers": len(items),
            "files_captured": sum(item["files_captured"] for item in items),
            "documents_scanned": sum(item["files_scanned"] for item in items),
            "files_verified": sum(item["files_verified"] for item in items),
            "files_returned_for_correction": sum(item["files_returned_for_correction"] for item in items),
        },
    )


@router.get("/estate/physical-file-tracking")
async def estate_physical_file_tracking_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, _ = await build_file_status_rows(db, user)
    by_file = {row["id"]: row for row in rows}
    items = []
    for estate_file in estate_files:
        file_row = by_file[str(estate_file.id)]
        identification = identification_for(estate_file)
        completed = file_row["digitisation_status"] == "verified"
        items.append(
            {
                "estate_file_id": str(estate_file.id),
                "estate_file_no": file_row["estate_file_no"],
                "masters_number": file_row["masters_number"],
                "estate_of_late": file_row["estate_of_late"],
                "physical_file_location": file_row["physical_file_location"],
                "box_number": text_value(identification.get("box_number")),
                "shelf_number": text_value(identification.get("shelf_number")),
                "registry_room": text_value(identification.get("registry_room")) or file_row["physical_file_location"],
                "file_movement_status": "Returned to Registry" if completed else "With Digitisation Officer",
                "officer_currently_handling_file": file_row["assigned_officer"],
                "date_removed_from_registry": iso_date(estate_file.created_at),
                "date_returned_to_registry": iso_date(estate_file.updated_at) if completed else None,
                "digitisation_status": file_row["capture_status"],
            }
        )
    return summary_response(
        items,
        {
            "files_currently_in_registry": sum(1 for item in items if item["file_movement_status"] == "Returned to Registry"),
            "files_removed_from_registry": sum(1 for item in items if item["file_movement_status"] != "Returned to Registry"),
            "files_with_missing_physical_location": sum(1 for item in items if not item["physical_file_location"]),
        },
    )


def estate_exception_rows(
    estate_files: list[Any],
    rows: list[dict[str, Any]],
    upload_counts: dict[uuid.UUID, int],
) -> list[dict[str, Any]]:
    duplicate_estate_numbers, duplicate_master_numbers = duplicate_identifier_sets(estate_files)
    by_id = {row["id"]: row for row in rows}
    items: list[dict[str, Any]] = []

    def add(estate_file, exception_type: str, severity: str, action: str, remarks: str = "") -> None:
        row = by_id[str(estate_file.id)]
        items.append(
            {
                "exception_type": exception_type,
                "severity": severity,
                "estate_file_id": str(estate_file.id),
                "estate_file_no": row["estate_file_no"],
                "masters_number": row["masters_number"],
                "estate_of_late": row["estate_of_late"],
                "office_or_region": row["region_or_office"],
                "assigned_officer": row["assigned_officer"],
                "detected_date": row["last_updated_date"],
                "days_open": days_between(getattr(estate_file, "updated_at", None)),
                "current_status": "Open",
                "action_required": action,
                "remarks": remarks,
            }
        )

    for estate_file in estate_files:
        file_row = by_id[str(estate_file.id)]
        if lower_value(estate_file.estate_file_no) in duplicate_estate_numbers:
            add(estate_file, "Duplicate Estate File No.", "High", "Review duplicate estate file number")
        if text_value(estate_file.masters_number) and lower_value(estate_file.masters_number) in duplicate_master_numbers:
            add(estate_file, "Duplicate Master's Number", "High", "Review duplicate Master's number")
        if not text_value(estate_file.masters_number):
            add(estate_file, "Missing Master's Number", "High", "Capture Master's number")
        if not estate_of_late(estate_file):
            add(estate_file, "Missing Estate of the Late", "High", "Capture estate name from file cover")
        if not has_scanned_cover(estate_file, upload_counts):
            add(estate_file, "Missing scanned file cover", "Medium", "Upload scanned file cover")
        if file_row["documents_uploaded"] == 0:
            add(estate_file, "No documents uploaded", "High", "Upload scanned documents")
        if file_row["poor_scan_quality"]:
            add(estate_file, "Poor scan quality", "Medium", "Review and re-scan poor quality documents")
        if not physical_location(estate_file):
            add(estate_file, "Physical file location missing", "High", "Capture physical file location")
        for scan in scanned_attachments_for(estate_file):
            if not text_value(scan.get("scan_type")):
                add(estate_file, "Uploaded document without classification", "Medium", "Classify uploaded scan")
            if not text_value(scan.get("folio_no")):
                add(estate_file, "Scanned document without folio number", "Low", "Link scan to folio number", text_value(scan.get("file_name")))
        for index_row in document_index_for(estate_file):
            if text_value(index_row.get("folio_no")) and not text_value(index_row.get("linked_scanned_document")):
                add(estate_file, "Folio entry without scanned document", "Medium", "Link folio entry to scanned document", text_value(index_row.get("folio_no")))
        for beneficiary in beneficiaries_for(estate_file):
            if not text_value(beneficiary.get("name_of_beneficiary")) or not text_value(beneficiary.get("book_no")) or not text_value(beneficiary.get("folio_no")):
                add(estate_file, "Beneficiary register row incomplete", "Low", "Complete beneficiary row if readable")
    return items


@router.get("/estate/exceptions")
async def estate_exceptions_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, upload_counts = await build_file_status_rows(db, user)
    items = estate_exception_rows(estate_files, rows, upload_counts)
    severity_counts = Counter(item["severity"] for item in items)
    return summary_response(
        items,
        {
            "total_exceptions": len(items),
            "high": severity_counts.get("High", 0),
            "medium": severity_counts.get("Medium", 0),
            "low": severity_counts.get("Low", 0),
        },
    )


@router.get("/estate/files/{estate_file_id}/digitisation-summary")
async def estate_digitisation_summary(
    estate_file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    rows, estate_files, upload_counts = await build_file_status_rows(db, user)
    estate_file = next((item for item in estate_files if item.id == estate_file_id), None)
    if estate_file is None:
        raise HTTPException(404, "Estate file not found")
    file_row = next(row for row in rows if row["id"] == str(estate_file.id))
    exceptions = [item for item in estate_exception_rows(estate_files, rows, upload_counts) if item["estate_file_id"] == str(estate_file.id)]
    activity_result = await db.execute(
        select(models.AuditEntry)
        .where(models.AuditEntry.resource_id == estate_file.id)
        .order_by(models.AuditEntry.created_at.desc())
        .limit(25)
    )
    return {
        "file": file_row,
        "sections": {
            "file_identification": identification_for(estate_file),
            "physical_file_location": {
                "location": physical_location(estate_file),
                "region_or_office": region_or_office(estate_file),
            },
            "capture_completeness": {
                "mandatory_field_issues": mandatory_field_issues(estate_file),
                "beneficiary_rows": len(beneficiaries_for(estate_file)),
                "document_index_rows": len(document_index_for(estate_file)),
                "scanned_attachments": len(scanned_attachments_for(estate_file)),
            },
            "scanned_file_cover_and_attachments": scanned_attachments_for(estate_file),
            "preliminary_documents": as_dict(metadata_for(estate_file).get("preliminary")),
            "letters_of_administration": as_dict(metadata_for(estate_file).get("letters_of_administration")),
            "accounts_checklist": as_dict(metadata_for(estate_file).get("accounts")),
            "beneficiary_register": beneficiaries_for(estate_file),
            "document_index": document_index_for(estate_file),
            "quality_check": quality_for(estate_file),
            "verification": {
                "verification_status": verification_status(estate_file),
                "verification_date": text_value(quality_for(estate_file).get("verification_date")),
                "verified_by": text_value(quality_for(estate_file).get("verified_by")),
            },
        },
        "exceptions": exceptions,
        "activity_timeline": [
            {
                "id": str(item.id),
                "action": item.action,
                "resource_type": item.resource_type,
                "created_at": item.created_at.isoformat(),
                "metadata": item.metadata_,
            }
            for item in activity_result.scalars().all()
        ],
    }


@router.get("/estate/export.csv")
async def estate_export_csv(
    report: str = Query("file-status"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    await rbac.require_permission(db, user, "reports.export")
    rows, _, _ = await build_file_status_rows(db, user)
    if report != "file-status":
        raise HTTPException(404, "CSV export is available for file-status")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Estate File No.",
            "Master's Number",
            "Estate of the Late",
            "Physical File Location",
            "Assigned Officer",
            "Date Received for Digitisation",
            "Capture Status",
            "Verification Status",
            "Documents Uploaded",
            "Scan Quality",
            "Last Updated Date",
            "Current Action Required",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row["estate_file_no"],
                row["masters_number"],
                row["estate_of_late"],
                row["physical_file_location"],
                row["assigned_officer"],
                row["date_received_for_digitisation"],
                row["capture_status"],
                row["verification_status"],
                row["documents_uploaded"],
                row["scan_quality"],
                row["last_updated_date"],
                row["current_action_required"],
            ]
        )
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="report.export",
            resource_type="estate_report",
            metadata_={"report": report, "format": "csv", "row_count": len(rows)},
        )
    )
    await db.commit()
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="estate-file-status-report.csv"'},
    )


@router.get("/export.csv")
async def export_report_csv(
    report: str = Query("usage"),
    db: AsyncSession = Depends(get_db),
    user=Depends(require_records_administrator),
):
    if report != "usage":
        raise HTTPException(404, "CSV export is not available for this report")
    metrics = await usage_metrics(db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["metric", "value"])
    for key, value in metrics.items():
        writer.writerow([key, value])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="usage-report.csv"'},
    )
