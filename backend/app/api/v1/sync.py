"""Desktop sync API foundation."""

import datetime
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, get_db
import app.models as models

router = APIRouter(prefix="/sync", tags=["sync"])


class SyncDeviceCreate(BaseModel):
    name: str
    platform: str
    selective_sync: dict = {}
    bandwidth_preference: str = "wifi_only"
    offline_enabled: bool = False


class SyncDeviceUpdate(BaseModel):
    selective_sync: dict | None = None
    bandwidth_preference: str | None = None
    offline_enabled: bool | None = None


class SyncEventCreate(BaseModel):
    device_id: uuid.UUID | None = None
    resource_type: str
    resource_id: uuid.UUID
    event_type: str
    revision: int
    payload: dict = {}


class ConflictCheck(BaseModel):
    resource_id: uuid.UUID
    local_revision: int
    server_revision: int


class SyncDeviceResponse(BaseModel):
    id: str
    name: str
    platform: str
    selective_sync: dict
    bandwidth_preference: str
    offline_enabled: bool
    is_revoked: bool
    last_seen_at: str | None
    created_at: str
    updated_at: str


class SyncEventResponse(BaseModel):
    id: str
    device_id: str | None
    resource_type: str
    resource_id: str
    event_type: str
    revision: int
    payload: dict
    created_at: str


def device_response(device) -> SyncDeviceResponse:
    return SyncDeviceResponse(
        id=str(device.id),
        name=device.name,
        platform=device.platform,
        selective_sync=device.selective_sync,
        bandwidth_preference=device.bandwidth_preference,
        offline_enabled=device.offline_enabled,
        is_revoked=device.is_revoked,
        last_seen_at=device.last_seen_at.isoformat() if device.last_seen_at else None,
        created_at=device.created_at.isoformat(),
        updated_at=device.updated_at.isoformat(),
    )


def event_response(event) -> SyncEventResponse:
    return SyncEventResponse(
        id=str(event.id),
        device_id=str(event.device_id) if event.device_id else None,
        resource_type=event.resource_type,
        resource_id=str(event.resource_id),
        event_type=event.event_type,
        revision=event.revision,
        payload=event.payload,
        created_at=event.created_at.isoformat(),
    )


async def get_owned_device(db: AsyncSession, device_id: uuid.UUID, user_id: uuid.UUID):
    result = await db.execute(select(models.SyncDevice).where(models.SyncDevice.id == device_id, models.SyncDevice.user_id == user_id))
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sync device not found")
    return device


@router.post("/devices", response_model=SyncDeviceResponse, status_code=status.HTTP_201_CREATED)
async def register_device(
    data: SyncDeviceCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    device = models.SyncDevice(
        user_id=user.id,
        name=data.name,
        platform=data.platform,
        selective_sync=data.selective_sync,
        bandwidth_preference=data.bandwidth_preference,
        offline_enabled=data.offline_enabled,
        last_seen_at=datetime.datetime.utcnow(),
    )
    db.add(device)
    await db.commit()
    await db.refresh(device)
    return device_response(device)


@router.get("/devices", response_model=list[SyncDeviceResponse])
async def list_devices(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    result = await db.execute(select(models.SyncDevice).where(models.SyncDevice.user_id == user.id).order_by(models.SyncDevice.created_at.desc()))
    return [device_response(device) for device in result.scalars().all()]


@router.patch("/devices/{device_id}", response_model=SyncDeviceResponse)
async def update_device(
    device_id: uuid.UUID,
    data: SyncDeviceUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    device = await get_owned_device(db, device_id, user.id)
    if data.selective_sync is not None:
        device.selective_sync = data.selective_sync
    if data.bandwidth_preference is not None:
        device.bandwidth_preference = data.bandwidth_preference
    if data.offline_enabled is not None:
        device.offline_enabled = data.offline_enabled
    device.last_seen_at = datetime.datetime.utcnow()
    await db.commit()
    await db.refresh(device)
    return device_response(device)


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_device(
    device_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    device = await get_owned_device(db, device_id, user.id)
    device.is_revoked = True
    await db.commit()
    return None


@router.post("/events", response_model=SyncEventResponse, status_code=status.HTTP_201_CREATED)
async def create_event(
    data: SyncEventCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    if data.device_id:
        await get_owned_device(db, data.device_id, user.id)
    event = models.SyncEvent(
        user_id=user.id,
        device_id=data.device_id,
        resource_type=data.resource_type,
        resource_id=data.resource_id,
        event_type=data.event_type,
        revision=data.revision,
        payload=data.payload,
    )
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return event_response(event)


@router.get("/changes")
async def list_changes(
    since_revision: int = Query(0, ge=0),
    cursor: uuid.UUID | None = Query(default=None),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    cursor_filter = models.SyncEvent.revision > since_revision
    if cursor is not None:
        cursor_result = await db.execute(
            select(models.SyncEvent).where(
                models.SyncEvent.id == cursor,
                models.SyncEvent.user_id == user.id,
            )
        )
        cursor_event = cursor_result.scalar_one_or_none()
        if cursor_event is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sync cursor not found")
        cursor_filter = or_(
            models.SyncEvent.revision > cursor_event.revision,
            and_(
                models.SyncEvent.revision == cursor_event.revision,
                models.SyncEvent.created_at > cursor_event.created_at,
            ),
            and_(
                models.SyncEvent.revision == cursor_event.revision,
                models.SyncEvent.created_at == cursor_event.created_at,
                models.SyncEvent.id > cursor_event.id,
            ),
        )
    result = await db.execute(
        select(models.SyncEvent)
        .where(models.SyncEvent.user_id == user.id, cursor_filter)
        .order_by(models.SyncEvent.revision.asc(), models.SyncEvent.created_at.asc(), models.SyncEvent.id.asc())
        .limit(limit + 1)
    )
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    events = [event_response(event).model_dump() for event in rows[:limit]]
    latest = max((event["revision"] for event in events), default=since_revision)
    next_cursor = str(rows[min(len(rows), limit) - 1].id) if rows else None
    return {"events": events, "latest_revision": latest, "has_more": has_more, "next_cursor": next_cursor}


@router.post("/conflicts")
async def check_conflict(
    data: ConflictCheck,
    user=Depends(get_current_active_user),
):
    return {
        "resource_id": str(data.resource_id),
        "has_conflict": data.local_revision < data.server_revision,
        "local_revision": data.local_revision,
        "server_revision": data.server_revision,
    }
