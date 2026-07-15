"""Sync API tests."""

import uuid

import pytest
from httpx import AsyncClient


async def auth_headers(client: AsyncClient, email: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "Sync User"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_sync_device_config_changes_conflicts_and_revocation(client: AsyncClient):
    headers = await auth_headers(client, "sync@test.com")
    workspace_id = str(uuid.uuid4())
    resource_id = str(uuid.uuid4())

    created = await client.post(
        "/api/v1/sync/devices",
        json={
            "name": "Desktop",
            "platform": "windows",
            "selective_sync": {"workspace_ids": [workspace_id]},
            "bandwidth_preference": "wifi_only",
            "offline_enabled": True,
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    device = created.json()
    assert device["selective_sync"]["workspace_ids"] == [workspace_id]
    assert device["bandwidth_preference"] == "wifi_only"
    assert device["offline_enabled"] is True

    updated = await client.patch(
        f"/api/v1/sync/devices/{device['id']}",
        json={"bandwidth_preference": "unrestricted", "offline_enabled": False},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["bandwidth_preference"] == "unrestricted"
    assert updated.json()["offline_enabled"] is False

    event = await client.post(
        "/api/v1/sync/events",
        json={
            "device_id": device["id"],
            "resource_type": "file",
            "resource_id": resource_id,
            "event_type": "file.updated",
            "revision": 4,
            "payload": {"name": "sync.txt"},
        },
        headers=headers,
    )
    assert event.status_code == 201, event.text

    changes = await client.get("/api/v1/sync/changes", params={"since_revision": 0}, headers=headers)
    assert changes.status_code == 200
    assert changes.json()["latest_revision"] == 4
    assert changes.json()["events"][0]["resource_id"] == resource_id

    for revision in (5, 6):
        await client.post(
            "/api/v1/sync/events",
            json={
                "device_id": device["id"],
                "resource_type": "file",
                "resource_id": resource_id,
                "event_type": "file.updated",
                "revision": revision,
            },
            headers=headers,
        )
    bounded_changes = await client.get(
        "/api/v1/sync/changes",
        params={"since_revision": 0, "limit": 2},
        headers=headers,
    )
    assert bounded_changes.status_code == 200
    assert len(bounded_changes.json()["events"]) == 2
    assert bounded_changes.json()["has_more"] is True

    conflict = await client.post(
        "/api/v1/sync/conflicts",
        json={"resource_id": resource_id, "local_revision": 2, "server_revision": 4},
        headers=headers,
    )
    assert conflict.status_code == 200
    assert conflict.json()["has_conflict"] is True

    revoked = await client.delete(f"/api/v1/sync/devices/{device['id']}", headers=headers)
    assert revoked.status_code == 204
    listed = await client.get("/api/v1/sync/devices", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["is_revoked"] is True


@pytest.mark.asyncio
async def test_sync_compound_cursor_does_not_skip_same_revision_events(client: AsyncClient):
    headers = await auth_headers(client, "sync-cursor@test.com")
    resource_ids = [str(uuid.uuid4()) for _ in range(3)]
    for resource_id in resource_ids:
        response = await client.post(
            "/api/v1/sync/events",
            json={
                "resource_type": "file",
                "resource_id": resource_id,
                "event_type": "file.updated",
                "revision": 7,
            },
            headers=headers,
        )
        assert response.status_code == 201

    first = await client.get("/api/v1/sync/changes", params={"limit": 2}, headers=headers)
    second = await client.get(
        "/api/v1/sync/changes",
        params={"limit": 2, "cursor": first.json()["next_cursor"]},
        headers=headers,
    )

    returned = [item["resource_id"] for item in first.json()["events"] + second.json()["events"]]
    assert returned == resource_ids
