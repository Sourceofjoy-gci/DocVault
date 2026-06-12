"""Webhook delivery helpers."""

import hashlib
import hmac
import json

from app.worker import celery_app


def sign_payload(secret: str, payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


@celery_app.task(name="app.tasks.webhooks.deliver_webhook")
def deliver_webhook(delivery_id: str) -> dict:
    return {"delivery_id": delivery_id, "queued": True}
