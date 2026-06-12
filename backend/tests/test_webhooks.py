"""Webhook tests."""

import hashlib
import hmac
import json

import pytest
from httpx import AsyncClient


async def auth_headers(client: AsyncClient, email: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "Webhook User"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_webhook_crud_signed_delivery_and_retry(client: AsyncClient):
    headers = await auth_headers(client, "webhooks@test.com")
    secret = "super-secret"

    created = await client.post(
        "/api/v1/webhooks",
        json={"url": "https://example.com/hook", "events": ["file.created"], "secret": secret},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    webhook = created.json()
    assert webhook["url"] == "https://example.com/hook"
    assert webhook["events"] == ["file.created"]
    assert webhook["is_active"] is True
    assert "secret" not in webhook

    listed = await client.get("/api/v1/webhooks", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == webhook["id"] for item in listed.json())

    updated = await client.patch(
        f"/api/v1/webhooks/{webhook['id']}",
        json={"is_active": False},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["is_active"] is False

    reenabled = await client.patch(
        f"/api/v1/webhooks/{webhook['id']}",
        json={"is_active": True},
        headers=headers,
    )
    assert reenabled.status_code == 200

    queued = await client.post(f"/api/v1/webhooks/{webhook['id']}/test", headers=headers)
    assert queued.status_code == 201, queued.text
    delivery = queued.json()
    assert delivery["status"] == "queued"
    assert delivery["event_type"] == "webhook.test"
    expected = hmac.new(
        secret.encode("utf-8"),
        json.dumps(delivery["payload"], sort_keys=True, separators=(",", ":")).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    assert delivery["signature"] == expected

    history = await client.get(f"/api/v1/webhooks/{webhook['id']}/deliveries", headers=headers)
    assert history.status_code == 200
    assert history.json()[0]["id"] == delivery["id"]

    retried = await client.post(f"/api/v1/webhooks/deliveries/{delivery['id']}/retry", headers=headers)
    assert retried.status_code == 200
    assert retried.json()["status"] == "queued"
    assert retried.json()["attempt_count"] == 1

    deleted = await client.delete(f"/api/v1/webhooks/{webhook['id']}", headers=headers)
    assert deleted.status_code == 204
