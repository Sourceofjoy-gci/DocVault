"""Administrative reporting endpoints."""

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
import app.models as models

router = APIRouter(prefix="/reports", tags=["reports"])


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
    user=Depends(require_role("admin")),
):
    return await usage_metrics(db)


@router.get("/sharing")
async def sharing_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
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
    user=Depends(require_role("admin")),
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
    user=Depends(require_role("admin")),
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
    user=Depends(require_role("admin")),
):
    jobs_by_status = await db.execute(select(models.IndexingJob.status, func.count(models.IndexingJob.id)).group_by(models.IndexingJob.status))
    return {
        "saved_search_count": await scalar_count(db, models.SavedSearch),
        "indexing_jobs_by_status": {status: int(count) for status, count in jobs_by_status.all()},
    }


@router.get("/storage")
async def storage_report(
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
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
    user=Depends(require_role("admin")),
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


@router.get("/export.csv")
async def export_report_csv(
    report: str = Query("usage"),
    db: AsyncSession = Depends(get_db),
    user=Depends(require_role("admin")),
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
