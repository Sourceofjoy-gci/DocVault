"""Webhook endpoint management."""

import datetime
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, get_db
import app.models as models
from app.tasks.webhooks import deliver_webhook, sign_payload

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class WebhookCreate(BaseModel):
    url: str
    events: list[str]
    secret: str | None = None


class WebhookUpdate(BaseModel):
    url: str | None = None
    events: list[str] | None = None
    secret: str | None = None
    is_active: bool | None = None


class WebhookResponse(BaseModel):
    id: str
    url: str
    events: list[str]
    is_active: bool
    created_at: str
    updated_at: str


class DeliveryResponse(BaseModel):
    id: str
    webhook_id: str
    event_type: str
    payload: dict
    signature: str
    status: str
    attempt_count: int
    last_error: str | None
    created_at: str
    updated_at: str


def webhook_response(webhook) -> WebhookResponse:
    return WebhookResponse(
        id=str(webhook.id),
        url=webhook.url,
        events=list(webhook.events or []),
        is_active=webhook.is_active,
        created_at=webhook.created_at.isoformat(),
        updated_at=webhook.updated_at.isoformat(),
    )


def delivery_response(delivery) -> DeliveryResponse:
    return DeliveryResponse(
        id=str(delivery.id),
        webhook_id=str(delivery.webhook_id),
        event_type=delivery.event_type,
        payload=delivery.payload,
        signature=delivery.signature,
        status=delivery.status,
        attempt_count=delivery.attempt_count,
        last_error=delivery.last_error,
        created_at=delivery.created_at.isoformat(),
        updated_at=delivery.updated_at.isoformat(),
    )


async def get_owned_webhook(db: AsyncSession, webhook_id: uuid.UUID, user_id: uuid.UUID):
    result = await db.execute(
        select(models.WebhookEndpoint).where(models.WebhookEndpoint.id == webhook_id, models.WebhookEndpoint.user_id == user_id)
    )
    webhook = result.scalar_one_or_none()
    if not webhook:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Webhook not found")
    return webhook


@router.post("", response_model=WebhookResponse, status_code=status.HTTP_201_CREATED)
async def create_webhook(
    data: WebhookCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    webhook = models.WebhookEndpoint(
        user_id=user.id,
        url=data.url,
        events=data.events,
        secret=data.secret or secrets.token_urlsafe(32),
    )
    db.add(webhook)
    await db.commit()
    await db.refresh(webhook)
    return webhook_response(webhook)


@router.get("", response_model=list[WebhookResponse])
async def list_webhooks(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    result = await db.execute(select(models.WebhookEndpoint).where(models.WebhookEndpoint.user_id == user.id).order_by(models.WebhookEndpoint.created_at.desc()))
    return [webhook_response(webhook) for webhook in result.scalars().all()]


@router.patch("/{webhook_id}", response_model=WebhookResponse)
async def update_webhook(
    webhook_id: uuid.UUID,
    data: WebhookUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    webhook = await get_owned_webhook(db, webhook_id, user.id)
    if data.url is not None:
        webhook.url = data.url
    if data.events is not None:
        webhook.events = data.events
    if data.secret is not None:
        webhook.secret = data.secret
    if data.is_active is not None:
        webhook.is_active = data.is_active
    await db.commit()
    await db.refresh(webhook)
    return webhook_response(webhook)


@router.delete("/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_webhook(
    webhook_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    webhook = await get_owned_webhook(db, webhook_id, user.id)
    await db.execute(delete(models.WebhookDelivery).where(models.WebhookDelivery.webhook_id == webhook.id))
    await db.delete(webhook)
    await db.commit()
    return None


@router.post("/{webhook_id}/test", response_model=DeliveryResponse, status_code=status.HTTP_201_CREATED)
async def queue_test_delivery(
    webhook_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    webhook = await get_owned_webhook(db, webhook_id, user.id)
    if not webhook.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "Webhook is inactive")
    payload = {
        "event": "webhook.test",
        "webhook_id": str(webhook.id),
        "queued_at": datetime.datetime.utcnow().isoformat(),
    }
    delivery = models.WebhookDelivery(
        webhook_id=webhook.id,
        event_type="webhook.test",
        payload=payload,
        signature=sign_payload(webhook.secret, payload),
        status="queued",
    )
    db.add(delivery)
    await db.commit()
    await db.refresh(delivery)
    try:
        deliver_webhook.delay(str(delivery.id))
    except Exception:
        pass
    return delivery_response(delivery)


@router.get("/{webhook_id}/deliveries", response_model=list[DeliveryResponse])
async def list_deliveries(
    webhook_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    webhook = await get_owned_webhook(db, webhook_id, user.id)
    result = await db.execute(
        select(models.WebhookDelivery).where(models.WebhookDelivery.webhook_id == webhook.id).order_by(models.WebhookDelivery.created_at.desc())
    )
    return [delivery_response(delivery) for delivery in result.scalars().all()]


@router.post("/deliveries/{delivery_id}/retry", response_model=DeliveryResponse)
async def retry_delivery(
    delivery_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_active_user),
):
    result = await db.execute(
        select(models.WebhookDelivery, models.WebhookEndpoint)
        .join(models.WebhookEndpoint, models.WebhookEndpoint.id == models.WebhookDelivery.webhook_id)
        .where(models.WebhookDelivery.id == delivery_id, models.WebhookEndpoint.user_id == user.id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Webhook delivery not found")
    delivery, webhook = row
    delivery.attempt_count += 1
    delivery.status = "queued"
    delivery.last_error = None
    delivery.signature = sign_payload(webhook.secret, delivery.payload)
    await db.commit()
    await db.refresh(delivery)
    try:
        deliver_webhook.delay(str(delivery.id))
    except Exception:
        pass
    return delivery_response(delivery)
