"""Comment and mention endpoints."""

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_active_user
import app.models as models
from app.services.permissions import require_permission

router = APIRouter(prefix="/comments", tags=["comments"])

MENTION_RE = re.compile(r"@([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")


class CreateCommentRequest(BaseModel):
    body: str

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        body = value.strip()
        if not body:
            raise ValueError("Comment body cannot be empty")
        if len(body) > 4000:
            raise ValueError("Comment body cannot exceed 4000 characters")
        return body


class CommentResponse(BaseModel):
    id: str
    file_id: str
    author_id: str
    body: str
    created_at: str
    updated_at: str


def _comment_response(comment) -> CommentResponse:
    return CommentResponse(
        id=str(comment.id),
        file_id=str(comment.file_id),
        author_id=str(comment.author_id),
        body=comment.body,
        created_at=comment.created_at.isoformat(),
        updated_at=comment.updated_at.isoformat(),
    )


def _mentioned_emails(body: str) -> set[str]:
    return {match.group(1).lower() for match in MENTION_RE.finditer(body)}


async def _create_mention_notifications(
    db: AsyncSession,
    actor,
    file_id: uuid.UUID,
    body: str,
) -> None:
    emails = _mentioned_emails(body)
    if not emails:
        return

    result = await db.execute(
        select(models.User).where(models.User.email.in_(emails), models.User.is_active == True)  # noqa: E712
    )
    mentioned_users = result.scalars().all()
    for mentioned_user in mentioned_users:
        if mentioned_user.id == actor.id:
            continue
        db.add(
            models.Notification(
                user_id=mentioned_user.id,
                actor_id=actor.id,
                type="mention",
                resource_type="file",
                resource_id=file_id,
                message=f"{actor.display_name or actor.email} mentioned you in a comment",
            )
        )


@router.post("/files/{file_id}", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_file_comment(
    file_id: uuid.UUID,
    data: CreateCommentRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """Create a comment on a file and notify mentioned users."""
    await require_permission(db, user, "file", file_id, "commenter")
    comment = models.Comment(file_id=file_id, author_id=user.id, body=data.body)
    db.add(comment)
    await db.flush()
    await _create_mention_notifications(db, user, file_id, data.body)
    db.add(
        models.AuditEntry(
            user_id=user.id,
            action="comment.create",
            resource_type="file",
            resource_id=file_id,
            metadata_={"comment_id": str(comment.id)},
        )
    )
    await db.commit()
    await db.refresh(comment)
    return _comment_response(comment)


@router.get("/files/{file_id}", response_model=list[CommentResponse])
async def list_file_comments(
    file_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    """List comments on a file visible to the current user."""
    await require_permission(db, user, "file", file_id, "viewer")
    result = await db.execute(
        select(models.Comment)
        .where(models.Comment.file_id == file_id)
        .order_by(models.Comment.created_at.asc())
    )
    return [_comment_response(comment) for comment in result.scalars().all()]
