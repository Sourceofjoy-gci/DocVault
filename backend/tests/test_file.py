"""File API tests."""

import io
import pytest
from unittest.mock import MagicMock
from httpx import AsyncClient
from sqlalchemy import select

import app.models as models


# ── Helpers (same pattern as test_folder.py) ───────────────────────────────────

async def get_auth_headers(client: AsyncClient, email: str, password: str = "password123") -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Test User"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def create_workspace(client: AsyncClient, headers: dict, name: str = "Test Workspace") -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": name, "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, ws_id: str, name: str = "Test Folder", parent_id: str | None = None) -> str:
    resp = await client.post(
        "/api/v1/folders",
        json={"name": name, "workspace_id": ws_id, "parent_id": parent_id},
        headers=headers,
    )
    return resp.json()["id"]


async def set_legacy_role(db_session, email: str, role: str) -> None:
    user = (
        await db_session.execute(select(models.User).where(models.User.email == email))
    ).scalar_one()
    user.role = role
    await db_session.commit()


# ── MinIO mock helper ───────────────────────────────────────────────────────────

class MockMinIOClient:
    """Thread-safe in-memory MinIO mock for testing."""

    def __init__(self):
        self._storage: dict[str, bytes] = {}
        self._buckets: set[str] = set()

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        data = Body.read()
        self._storage[Key] = data
        return MagicMock()

    def get_object(self, Bucket, Key):
        data = self._storage.get(Key, b"")
        body = MagicMock()
        body.read.return_value = data
        body.iter_chunks = lambda chunk_size: [data[i:i+chunk_size] for i in range(0, len(data), chunk_size)]
        body.close = MagicMock()
        return {"Body": body}

    def head_bucket(self, Bucket):
        if Bucket not in self._buckets:
            raise Exception("Bucket does not exist")

    def create_bucket(self, Bucket):
        self._buckets.add(Bucket)

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"http://minio.mock/presigned/{Params['Key']}?expires={ExpiresIn}"


# ── Fixtures ───────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()

    def _get_client():
        return mock_client

    def _get_bucket():
        return "docuvault"

    monkeypatch.setattr("app.api.v1.files.get_minio_client", _get_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", _get_bucket)
    return mock_client


# ── Tests ────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_upload_file(client: AsyncClient, mock_minio):
    """Upload a small text file returns 201 and creates FileRecord + FileVersion."""
    headers = await get_auth_headers(client, "upload@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    file_content = b"Hello, DocuVault!"
    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("hello.txt", io.BytesIO(file_content), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert response.status_code == 201, f"Expected 201 got {response.status_code}: {response.text[:200]}"
    data = response.json()
    assert data["name"] == "hello.txt"
    assert data["size_bytes"] == len(file_content)
    assert data["mime_type"] == "text/plain"
    assert data["folder_id"] == folder_id
    assert data["duplicate"] is False
    assert "id" in data
    assert "current_version_id" in data


@pytest.mark.asyncio
async def test_upload_duplicate_file(client: AsyncClient, mock_minio):
    """Uploading identical content twice returns duplicate=true on second upload."""
    headers = await get_auth_headers(client, "dup@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    file_content = b"Duplicate content"

    # First upload
    r1 = await client.post(
        "/api/v1/files/upload",
        files={"file": ("original.txt", io.BytesIO(file_content), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert r1.status_code == 201
    first_id = r1.json()["id"]
    assert r1.json()["duplicate"] is False

    # Second upload same content
    r2 = await client.post(
        "/api/v1/files/upload",
        files={"file": ("copy.txt", io.BytesIO(file_content), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert r2.status_code == 201
    assert r2.json()["duplicate"] is True
    assert r2.json()["existing_id"] == first_id


@pytest.mark.asyncio
async def test_upload_rejects_file_larger_than_limit(client: AsyncClient, mock_minio, monkeypatch):
    """Upload rejects files larger than configured max size."""
    import app.api.v1.files as files_api

    monkeypatch.setattr(files_api, "MAX_FILE_SIZE", 4)
    headers = await get_auth_headers(client, "upload-size@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("large.txt", io.BytesIO(b"too large"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )

    assert response.status_code == 413


@pytest.mark.asyncio
async def test_upload_rejects_blocked_mime_type(client: AsyncClient, mock_minio):
    """Upload rejects configured blocked MIME types."""
    headers = await get_auth_headers(client, "upload-mime@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("malware.exe", io.BytesIO(b"MZ"), "application/x-msdownload")},
        data={"folder_id": folder_id},
        headers=headers,
    )

    assert response.status_code == 415


@pytest.mark.asyncio
async def test_upload_requires_folder_permission(client: AsyncClient, mock_minio):
    """Users cannot upload into folders they cannot access."""
    owner_headers = await get_auth_headers(client, "upload-owner@test.com")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    other_headers = await get_auth_headers(client, "upload-other@test.com")

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("private.txt", io.BytesIO(b"private"), "text/plain")},
        data={"folder_id": folder_id},
        headers=other_headers,
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_upload_into_ensured_folder_hierarchy(client: AsyncClient, mock_minio):
    """Folder uploads can create a hierarchy and upload files into the final folder."""
    headers = await get_auth_headers(client, "folder-upload@test.com")
    ws_id = await create_workspace(client, headers)

    ensure_response = await client.post(
        "/api/v1/folders/ensure-path",
        json={"workspace_id": ws_id, "path": ["Projects", "Specs", "Final"]},
        headers=headers,
    )
    assert ensure_response.status_code == 200, ensure_response.text
    leaf_folder_id = ensure_response.json()["folder"]["id"]

    upload_response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("prd.txt", io.BytesIO(b"folder upload"), "text/plain")},
        data={"folder_id": leaf_folder_id},
        headers=headers,
    )
    assert upload_response.status_code == 201, upload_response.text
    assert upload_response.json()["folder_id"] == leaf_folder_id

    contents_response = await client.get(
        f"/api/v1/folders/{leaf_folder_id}/contents",
        headers=headers,
    )
    assert contents_response.status_code == 200
    names = {item["name"] for item in contents_response.json()["items"]}
    assert "prd.txt" in names


@pytest.mark.asyncio
async def test_download_file(client: AsyncClient, mock_minio):
    """Download returns file content matching the upload."""
    headers = await get_auth_headers(client, "download@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    file_content = b"Download test content"
    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("download.txt", io.BytesIO(file_content), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    download_r = await client.get(f"/api/v1/files/{file_id}", headers=headers)
    assert download_r.status_code == 200
    assert download_r.content == file_content
    assert download_r.headers["content-disposition"] == 'attachment; filename="download.txt"'


@pytest.mark.asyncio
async def test_download_nonexistent_file(client: AsyncClient, mock_minio):
    """Downloading non-existent file returns 404."""
    headers = await get_auth_headers(client, "missing@test.com")
    import uuid
    fake_id = str(uuid.uuid4())
    response = await client.get(f"/api/v1/files/{fake_id}", headers=headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_preview_image_file_returns_api_url(client: AsyncClient, mock_minio):
    """Preview returns an API URL instead of an internal MinIO URL."""
    headers = await get_auth_headers(client, "preview-image@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("image.png", io.BytesIO(b"png bytes"), "image/png")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    preview_r = await client.get(f"/api/v1/files/{file_id}/preview", headers=headers)
    assert preview_r.status_code == 200
    body = preview_r.json()
    assert body["url"] == f"/api/v1/files/{file_id}/preview/content"
    assert "minio" not in body["url"]
    assert body["expires_in"] == 3600


@pytest.mark.asyncio
async def test_preview_content_streams_supported_file_inline(client: AsyncClient, mock_minio):
    """Preview content streams supported files through the API for browser rendering."""
    headers = await get_auth_headers(client, "preview-pdf@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    file_content = b"%PDF"
    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("document.pdf", io.BytesIO(file_content), "application/pdf")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    preview_r = await client.get(f"/api/v1/files/{file_id}/preview/content", headers=headers)
    assert preview_r.status_code == 200
    assert preview_r.content == file_content
    assert preview_r.headers["content-type"] == "application/pdf"
    assert preview_r.headers["content-disposition"] == 'inline; filename="document.pdf"'


@pytest.mark.asyncio
async def test_preview_content_streams_duplicate_file_inline(client: AsyncClient, mock_minio):
    """Duplicate uploads reuse the stored object so previews still render."""
    headers = await get_auth_headers(client, "preview-duplicate@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    file_content = b"%PDF duplicate content"
    first_upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("document.pdf", io.BytesIO(file_content), "application/pdf")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert first_upload.status_code == 201

    duplicate_upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("document-copy.pdf", io.BytesIO(file_content), "application/pdf")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert duplicate_upload.status_code == 201
    assert duplicate_upload.json()["duplicate"] is True

    file_id = duplicate_upload.json()["id"]
    preview_r = await client.get(f"/api/v1/files/{file_id}/preview/content", headers=headers)
    assert preview_r.status_code == 200
    assert preview_r.content == file_content
    assert preview_r.headers["content-disposition"] == 'inline; filename="document-copy.pdf"'


@pytest.mark.asyncio
async def test_preview_rejects_unsupported_file_type(client: AsyncClient, mock_minio):
    """Preview returns a clear 400 for unsupported file types."""
    headers = await get_auth_headers(client, "preview-unsupported@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("notes.txt", io.BytesIO(b"plain text"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    preview_r = await client.get(f"/api/v1/files/{file_id}/preview", headers=headers)
    assert preview_r.status_code == 400
    assert preview_r.json()["detail"] == "Preview not available for this file type"


@pytest.mark.asyncio
async def test_rename_file(client: AsyncClient, mock_minio):
    """PATCH rename updates file name in DB."""
    headers = await get_auth_headers(client, "rename@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("old.txt", io.BytesIO(b"content"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    rename_r = await client.patch(
        f"/api/v1/files/{file_id}",
        json={"name": "new_name.txt"},
        headers=headers,
    )
    assert rename_r.status_code == 200
    assert rename_r.json()["name"] == "new_name.txt"


@pytest.mark.asyncio
async def test_move_file(client: AsyncClient, mock_minio):
    """Moving file to different folder updates folder_id."""
    headers = await get_auth_headers(client, "move@test.com")
    ws_id = await create_workspace(client, headers)
    folder_a = await create_folder(client, headers, ws_id, "Folder A")
    folder_b = await create_folder(client, headers, ws_id, "Folder B")

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("moveme.txt", io.BytesIO(b"content"), "text/plain")},
        data={"folder_id": folder_a},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    move_r = await client.post(
        f"/api/v1/files/{file_id}/move",
        json={"folder_id": folder_b},
        headers=headers,
    )
    assert move_r.status_code == 200
    assert move_r.json()["folder_id"] == folder_b


@pytest.mark.asyncio
async def test_soft_delete_file(client: AsyncClient, mock_minio):
    """DELETE sets is_deleted=True and deleted_at."""
    headers = await get_auth_headers(client, "delete@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("delete.txt", io.BytesIO(b"content"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    del_r = await client.delete(f"/api/v1/files/{file_id}", headers=headers)
    assert del_r.status_code == 200

    # Verify via info endpoint
    info_r = await client.get(f"/api/v1/files/{file_id}/info", headers=headers)
    assert info_r.status_code == 200
    assert info_r.json()["is_deleted"] is True
    assert info_r.json()["deleted_at"] is not None


@pytest.mark.asyncio
async def test_restore_file(client: AsyncClient, mock_minio):
    """POST /restore clears is_deleted."""
    headers = await get_auth_headers(client, "restore@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("restore.txt", io.BytesIO(b"content"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    await client.delete(f"/api/v1/files/{file_id}", headers=headers)
    restore_r = await client.post(f"/api/v1/files/{file_id}/restore", headers=headers)
    assert restore_r.status_code == 200

    info_r = await client.get(f"/api/v1/files/{file_id}/info", headers=headers)
    assert info_r.status_code == 200
    assert info_r.json()["is_deleted"] is False


@pytest.mark.asyncio
async def test_permanent_delete_file_removes_trashed_file(
    client: AsyncClient, db_session, mock_minio
):
    """Permanent delete removes a trashed file from the application."""
    headers = await get_auth_headers(client, "permanent-file@test.com")
    await set_legacy_role(db_session, "permanent-file@test.com", "admin")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("remove.txt", io.BytesIO(b"remove me"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]
    await client.delete(f"/api/v1/files/{file_id}", headers=headers)

    delete_r = await client.delete(f"/api/v1/files/{file_id}/permanent", headers=headers)
    assert delete_r.status_code == 204

    info_r = await client.get(f"/api/v1/files/{file_id}/info", headers=headers)
    assert info_r.status_code == 404


@pytest.mark.asyncio
async def test_permanent_delete_folder_blocks_files_under_legal_hold(
    client: AsyncClient, db_session, mock_minio
):
    """Permanent folder delete refuses to delete contained files under active legal hold."""
    headers = await get_auth_headers(client, "permanent-folder-hold@test.com")
    await set_legacy_role(db_session, "permanent-folder-hold@test.com", "admin")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("held.txt", io.BytesIO(b"held"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    hold_r = await client.post(
        "/api/v1/governance/legal-holds",
        json={"file_id": file_id, "reason": "Investigation"},
        headers=headers,
    )
    assert hold_r.status_code == 201

    await client.delete(f"/api/v1/folders/{folder_id}", headers=headers)
    delete_r = await client.delete(f"/api/v1/folders/{folder_id}/permanent", headers=headers)

    assert delete_r.status_code == 409
    assert "legal hold" in delete_r.json()["detail"].lower()


@pytest.mark.asyncio
async def test_star_file_lists_in_starred(client: AsyncClient, mock_minio):
    """POST /star marks a file for the current user and /starred lists it once."""
    headers = await get_auth_headers(client, "star@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("starred.txt", io.BytesIO(b"important"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    star_r = await client.post(f"/api/v1/files/{file_id}/star", headers=headers)
    assert star_r.status_code == 201
    assert star_r.json()["file_id"] == file_id
    assert star_r.json()["starred"] is True

    second_star_r = await client.post(f"/api/v1/files/{file_id}/star", headers=headers)
    assert second_star_r.status_code == 200
    assert second_star_r.json()["file_id"] == file_id
    assert second_star_r.json()["starred"] is True

    starred_r = await client.get("/api/v1/files/starred", headers=headers)
    assert starred_r.status_code == 200
    starred = starred_r.json()
    assert [item["id"] for item in starred] == [file_id]
    assert starred[0]["name"] == "starred.txt"


@pytest.mark.asyncio
async def test_unstar_file_removes_from_starred(client: AsyncClient, mock_minio):
    """DELETE /star removes the current user's star without deleting the file."""
    headers = await get_auth_headers(client, "unstar@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("unstarred.txt", io.BytesIO(b"temporary"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]
    await client.post(f"/api/v1/files/{file_id}/star", headers=headers)

    unstar_r = await client.delete(f"/api/v1/files/{file_id}/star", headers=headers)
    assert unstar_r.status_code == 204

    starred_r = await client.get("/api/v1/files/starred", headers=headers)
    assert starred_r.status_code == 200
    assert starred_r.json() == []


@pytest.mark.asyncio
async def test_star_file_requires_file_access(client: AsyncClient, mock_minio):
    """Users cannot star files they cannot view."""
    owner_headers = await get_auth_headers(client, "star-owner@test.com")
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("private.txt", io.BytesIO(b"private"), "text/plain")},
        data={"folder_id": folder_id},
        headers=owner_headers,
    )
    file_id = upload_r.json()["id"]

    other_headers = await get_auth_headers(client, "star-other@test.com")
    star_r = await client.post(f"/api/v1/files/{file_id}/star", headers=other_headers)
    assert star_r.status_code == 404


@pytest.mark.asyncio
async def test_version_restore(client: AsyncClient, mock_minio):
    """Create v1, then v2, restore v1, verify current_version_id points to v1."""
    headers = await get_auth_headers(client, "versionrestore@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    # Upload v1
    r1 = await client.post(
        "/api/v1/files/upload",
        files={"file": ("doc.txt", io.BytesIO(b"Version 1"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = r1.json()["id"]
    v1_id = r1.json()["current_version_id"]

    # Upload v2
    r2 = await client.post(
        f"/api/v1/files/{file_id}/versions",
        files={"file": ("doc.txt", io.BytesIO(b"Version 2"), "text/plain")},
        headers=headers,
    )
    assert r2.status_code == 201
    assert r2.json()["version_number"] == 2

    # Restore v1
    restore_r = await client.post(
        f"/api/v1/files/{file_id}/restore/{v1_id}",
        headers=headers,
    )
    assert restore_r.status_code == 201
    new_v_id = restore_r.json()["version_id"]

    # Verify current version is the restored copy (v3 = copy of v1)
    info_r = await client.get(f"/api/v1/files/{file_id}/info", headers=headers)
    assert info_r.json()["current_version_id"] == new_v_id

    # Verify versions list has 3 versions
    versions_r = await client.get(f"/api/v1/files/{file_id}/versions", headers=headers)
    assert len(versions_r.json()) == 3
    versions = versions_r.json()
    restored_version = next(v for v in versions if v["id"] == new_v_id)
    original_version = next(v for v in versions if v["id"] == v1_id)
    assert restored_version["is_current"] is True
    assert original_version["is_current"] is False
    assert restored_version["restored_from_version_id"] == v1_id

    activity_r = await client.get(f"/api/v1/activity/files/{file_id}", headers=headers)
    assert activity_r.status_code == 200
    assert any(item["message"] == "version.restore" for item in activity_r.json())


@pytest.mark.asyncio
async def test_version_list_includes_note_and_uploader_display(client: AsyncClient, mock_minio):
    """Version list includes change notes and uploader display metadata."""
    headers = await get_auth_headers(client, "versionmeta@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)
    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("versioned.txt", io.BytesIO(b"Version 1"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]

    new_version_r = await client.post(
        f"/api/v1/files/{file_id}/versions",
        files={"file": ("versioned.txt", io.BytesIO(b"Version 2"), "text/plain")},
        data={"change_note": "Added approved copy"},
        headers=headers,
    )
    assert new_version_r.status_code == 201
    assert new_version_r.json()["change_note"] == "Added approved copy"

    versions_r = await client.get(f"/api/v1/files/{file_id}/versions", headers=headers)
    assert versions_r.status_code == 200
    versions = versions_r.json()
    second_version = next(v for v in versions if v["version_number"] == 2)
    assert second_version["change_note"] == "Added approved copy"
    assert second_version["created_by_email"] == "versionmeta@test.com"
    assert second_version["created_by_display_name"] == "Test User"
    assert second_version["is_current"] is True
