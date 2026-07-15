"""Security, malware scanning, and quarantine tests."""

import io
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select

import app.models as models
from app.services import rbac


async def register_and_login(
    client: AsyncClient,
    email: str,
    db_session=None,
    role: str | None = None,
) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0]},
    )
    if role and db_session is not None:
        result = await db_session.execute(select(models.User).where(models.User.email == email))
        user = result.scalar_one()
        user.role = role
        if role == "admin":
            await rbac.assign_role_to_user(
                db_session, target_user_id=user.id, role_slug="master", assigned_by=user.id
            )
        await db_session.commit()
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": "Security Workspace", "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, ws_id: str) -> str:
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Security Folder", "workspace_id": ws_id},
        headers=headers,
    )
    return resp.json()["id"]


class MockMinIOClient:
    def __init__(self):
        self._storage: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        self._storage[Key] = Body.read()
        return MagicMock()

    def get_object(self, Bucket, Key):
        data = self._storage.get(Key, b"")
        obj = MagicMock()
        obj.read.return_value = data
        obj.read_chunk = lambda size: [data[i:i + size] for i in range(0, len(data), size)]
        obj.close = MagicMock()
        return obj

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"http://minio.mock/{Params['Key']}?expires={ExpiresIn}"


@pytest.fixture
def mock_minio(monkeypatch):
    client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return client


@pytest.fixture
def scan_calls(monkeypatch):
    calls: list[str] = []

    class FakeScanTask:
        def delay(self, file_version_id):
            calls.append(str(file_version_id))

    monkeypatch.setattr("app.api.v1.files.task_virus_scan", FakeScanTask(), raising=False)
    return calls


async def upload_image(client: AsyncClient, headers: dict, folder_id: str) -> dict:
    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("scan.png", io.BytesIO(b"png-data"), "image/png")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


async def user_id_from_headers(client: AsyncClient, headers: dict) -> str:
    response = await client.get("/api/v1/auth/me", headers=headers)
    return response.json()["id"]


@pytest.mark.asyncio
async def test_technical_administrator_cannot_administer_quarantine(client: AsyncClient, db_session):
    email = "quarantine-technical-admin@test.com"
    headers = await register_and_login(client, email)
    result = await db_session.execute(select(models.User).where(models.User.email == email))
    user = result.scalar_one()
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=user.id,
        role_slug="system_administrator",
        assigned_by=user.id,
    )
    await db_session.commit()

    response = await client.get("/api/v1/security/quarantine", headers=headers)

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_upload_queues_malware_scan(client: AsyncClient, mock_minio, scan_calls):
    headers = await register_and_login(client, "scan-queue@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    uploaded = await upload_image(client, headers, folder_id)

    assert scan_calls == [uploaded["current_version_id"]]


@pytest.mark.asyncio
async def test_quarantined_file_blocks_download_and_preview(client: AsyncClient, db_session, mock_minio):
    owner_headers = await register_and_login(client, "quarantine-owner@test.com")
    admin_headers = await register_and_login(client, "quarantine-admin@test.com", db_session, role="admin")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    uploaded = await upload_image(client, owner_headers, folder_id)
    file_id = uploaded["id"]
    version_id = uploaded["current_version_id"]

    quarantine = await client.post(
        f"/api/v1/security/versions/{version_id}/quarantine",
        json={"reason": "test signature"},
        headers=admin_headers,
    )
    assert quarantine.status_code == 200

    download = await client.get(f"/api/v1/files/{file_id}", headers=owner_headers)
    preview = await client.get(f"/api/v1/files/{file_id}/preview", headers=owner_headers)

    assert download.status_code == 423
    assert preview.status_code == 423


@pytest.mark.asyncio
async def test_pending_scan_blocks_download_and_preview_when_scanning_is_required(
    client: AsyncClient, mock_minio, scan_calls, monkeypatch
):
    monkeypatch.setattr(
        "app.api.v1.files.settings",
        SimpleNamespace(MALWARE_SCAN_REQUIRED=True, API_V1_PREFIX="/api/v1"),
    )
    owner_headers = await register_and_login(client, "pending-scan-owner@test.com")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    uploaded = await upload_image(client, owner_headers, folder_id)

    download = await client.get(f"/api/v1/files/{uploaded['id']}", headers=owner_headers)
    preview = await client.get(
        f"/api/v1/files/{uploaded['id']}/preview", headers=owner_headers
    )

    assert scan_calls == [uploaded["current_version_id"]]
    assert download.status_code == 423
    assert preview.status_code == 423


@pytest.mark.asyncio
async def test_admin_can_list_release_and_delete_quarantine(client: AsyncClient, db_session, mock_minio):
    owner_headers = await register_and_login(client, "quarantine-manage@test.com")
    admin_headers = await register_and_login(client, "quarantine-manager@test.com", db_session, role="admin")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    uploaded = await upload_image(client, owner_headers, folder_id)
    file_id = uploaded["id"]
    version_id = uploaded["current_version_id"]
    await client.post(
        f"/api/v1/security/versions/{version_id}/quarantine",
        json={"reason": "test signature"},
        headers=admin_headers,
    )

    listed = await client.get("/api/v1/security/quarantine", headers=admin_headers)
    assert listed.status_code == 200
    assert listed.json()[0]["version_id"] == version_id

    released = await client.post(f"/api/v1/security/versions/{version_id}/release", headers=admin_headers)
    assert released.status_code == 200
    assert released.json()["scan_status"] == "clean"
    download = await client.get(f"/api/v1/files/{file_id}", headers=owner_headers)
    assert download.status_code == 200

    await client.post(
        f"/api/v1/security/versions/{version_id}/quarantine",
        json={"reason": "delete test"},
        headers=admin_headers,
    )
    deleted = await client.delete(f"/api/v1/security/versions/{version_id}", headers=admin_headers)
    assert deleted.status_code == 204
    info = await client.get(f"/api/v1/files/{file_id}/info", headers=owner_headers)
    assert info.status_code == 404


@pytest.mark.asyncio
async def test_quarantine_delete_rejects_file_under_legal_hold(client: AsyncClient, db_session, mock_minio):
    owner_headers = await register_and_login(client, "quarantine-held-owner@test.com")
    admin_headers = await register_and_login(client, "quarantine-held-admin@test.com", db_session, role="admin")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    uploaded = await upload_image(client, owner_headers, folder_id)
    await client.post(
        f"/api/v1/security/versions/{uploaded['current_version_id']}/quarantine",
        json={"reason": "review"},
        headers=admin_headers,
    )
    await client.post(
        "/api/v1/governance/legal-holds",
        json={"file_id": uploaded["id"], "reason": "active case"},
        headers=owner_headers,
    )

    deleted = await client.delete(
        f"/api/v1/security/versions/{uploaded['current_version_id']}",
        headers=admin_headers,
    )

    assert deleted.status_code == 409
    assert "legal hold" in deleted.json()["detail"].lower()


@pytest.mark.asyncio
async def test_infected_verdict_cannot_be_overwritten_or_released(client: AsyncClient, db_session, mock_minio):
    owner_headers = await register_and_login(client, "infected-owner@test.com")
    admin_headers = await register_and_login(client, "infected-admin@test.com", db_session, role="admin")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    uploaded = await upload_image(client, owner_headers, folder_id)
    version_result = await db_session.execute(
        select(models.FileVersion).where(
            models.FileVersion.id == uuid.UUID(uploaded["current_version_id"])
        )
    )
    version = version_result.scalar_one()
    version.virus_scan_status = "infected"
    await db_session.commit()

    released = await client.post(
        f"/api/v1/security/versions/{version.id}/release", headers=admin_headers
    )
    overwritten = await client.post(
        f"/api/v1/security/versions/{version.id}/quarantine",
        json={"reason": "manual override"},
        headers=admin_headers,
    )

    assert released.status_code == 409
    assert overwritten.status_code == 409


@pytest.mark.asyncio
async def test_file_and_folder_ownership_transfer(client: AsyncClient, mock_minio):
    owner_headers = await register_and_login(client, "transfer-owner@test.com")
    recipient_headers = await register_and_login(client, "transfer-recipient@test.com")
    recipient_id = await user_id_from_headers(client, recipient_headers)
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    uploaded = await upload_image(client, owner_headers, folder_id)

    file_transfer = await client.post(
        f"/api/v1/files/{uploaded['id']}/transfer-ownership",
        json={"new_owner_id": recipient_id},
        headers=owner_headers,
    )
    folder_transfer = await client.post(
        f"/api/v1/folders/{folder_id}/transfer-ownership",
        json={"new_owner_id": recipient_id},
        headers=owner_headers,
    )

    assert file_transfer.status_code == 200
    assert file_transfer.json()["uploaded_by"] == recipient_id
    assert folder_transfer.status_code == 200
    assert folder_transfer.json()["created_by_id"] == recipient_id
    assert (await client.get(f"/api/v1/files/{uploaded['id']}/info", headers=recipient_headers)).status_code == 200
    assert (await client.get(f"/api/v1/folders/{folder_id}", headers=recipient_headers)).status_code == 200


@pytest.mark.asyncio
async def test_data_protection_policy_blocks_download_and_preview(client: AsyncClient, mock_minio):
    owner_headers = await register_and_login(client, "protection-owner@test.com")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    uploaded = await upload_image(client, owner_headers, folder_id)
    file_id = uploaded["id"]

    policy = await client.put(
        f"/api/v1/data-protection/files/{file_id}/policy",
        json={"downloads_disabled": True, "previews_disabled": True, "reason": "restricted"},
        headers=owner_headers,
    )
    assert policy.status_code == 200
    assert policy.json()["downloads_disabled"] is True

    assert (await client.get(f"/api/v1/files/{file_id}", headers=owner_headers)).status_code == 403
    assert (await client.get(f"/api/v1/files/{file_id}/preview", headers=owner_headers)).status_code == 403

    released = await client.put(
        f"/api/v1/data-protection/files/{file_id}/policy",
        json={"downloads_disabled": False, "previews_disabled": False, "reason": None},
        headers=owner_headers,
    )
    assert released.status_code == 200
    assert (await client.get(f"/api/v1/files/{file_id}", headers=owner_headers)).status_code == 200
    assert (await client.get(f"/api/v1/files/{file_id}/preview", headers=owner_headers)).status_code == 200
