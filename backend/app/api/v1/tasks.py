"""Celery task status API."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.worker import celery_app


router = APIRouter(prefix="/tasks", tags=["tasks"])


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str  # PENDING, STARTED, SUCCESS, FAILURE, RETRY


class TaskResultResponse(BaseModel):
    task_id: str
    status: str
    result: dict | None = None


@router.get("/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """Return the current status of a Celery task."""
    result = celery_app.AsyncResult(task_id)
    return TaskStatusResponse(task_id=task_id, status=result.state)


@router.get("/{task_id}/result", response_model=TaskResultResponse)
async def get_task_result(task_id: str):
    """Return the result of a Celery task if ready."""
    result = celery_app.AsyncResult(task_id)
    if result.state == "PENDING":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not ready or does not exist",
        )
    return TaskResultResponse(
        task_id=task_id,
        status=result.state,
        result=result.result if result.ready() else None,
    )