"""OCR and indexing job tests."""

import io
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient


async def get_auth_headers(client: AsyncClient, email: str, password: str = "password123") -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Test User"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": "OCR Workspace", "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, ws_id: str) -> str:
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "OCR Folder", "workspace_id": ws_id},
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
        obj.close = MagicMock()
        return obj


@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return mock_client


@pytest.mark.asyncio
async def test_create_ocr_indexing_job(client: AsyncClient, mock_minio):
    """Users with file access can create an OCR/indexing job for a file."""
    headers = await get_auth_headers(client, "ocr-create@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("scan.txt", io.BytesIO(b"ocr text"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload.json()["id"]

    response = await client.post(f"/api/v1/indexing/files/{file_id}/ocr", headers=headers)

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["file_id"] == file_id
    assert data["status"] == "queued"
    assert data["job_type"] == "ocr"

    duplicate = await client.post(f"/api/v1/indexing/files/{file_id}/ocr", headers=headers)
    assert duplicate.status_code == 409


@pytest.mark.asyncio
async def test_update_indexing_job_status_and_failure(client: AsyncClient, mock_minio):
    """Clients cannot forge worker-owned OCR job state."""
    headers = await get_auth_headers(client, "ocr-failure@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("scan.txt", io.BytesIO(b"ocr text"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    job = await client.post(f"/api/v1/indexing/files/{upload.json()['id']}/ocr", headers=headers)
    job_id = job.json()["id"]

    response = await client.patch(
        f"/api/v1/indexing/jobs/{job_id}",
        json={"status": "failed", "error_message": "OCR engine unavailable"},
        headers=headers,
    )

    assert response.status_code == 405


@pytest.mark.asyncio
async def test_required_malware_verdict_blocks_ocr_queue(client: AsyncClient, mock_minio, monkeypatch):
    headers = await get_auth_headers(client, "ocr-pending@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("pending.txt", io.BytesIO(b"not scanned"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    monkeypatch.setattr("app.api.v1.indexing.settings.MALWARE_SCAN_REQUIRED", True)

    response = await client.post(
        f"/api/v1/indexing/files/{upload.json()['id']}/ocr",
        headers=headers,
    )

    assert response.status_code == 423


@pytest.mark.asyncio
async def test_ocr_service_extracts_text_for_indexing():
    """OCR service boundary returns extractable text for text-like files."""
    from app.services.ocr import extract_text

    result = await extract_text("scan.txt", "text/plain", b"recognized words")

    assert result == "recognized words"
