"""Integration tests for search, trash, and health endpoints."""

import io
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import User
from app.services import rbac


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


async def register_user(client: AsyncClient, email: str, password: str = "password123") -> tuple[dict, str]:
    register_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Test User"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, register_resp.json()["id"]


async def get_admin_headers(client: AsyncClient, db_session, email: str) -> dict:
    headers, _ = await register_user(client, email)
    result = await db_session.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.role = "admin"
    await rbac.assign_role_to_user(
        db_session, target_user_id=user.id, role_slug="master", assigned_by=user.id
    )
    await db_session.commit()
    db_session.expire_all()
    return headers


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


class IntegrationMinIOClient:
    def __init__(self):
        self._storage = {}

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        self._storage[Key] = Body.read()

    def get_object(self, Bucket, Key):
        from unittest.mock import MagicMock

        data = self._storage.get(Key, b"")
        body = MagicMock()
        body.read.return_value = data
        body.iter_chunks = lambda size: [data[i:i + size] for i in range(0, len(data), size)]
        body.close = MagicMock()
        return {"Body": body}

    def head_bucket(self, Bucket):
        pass

    def create_bucket(self, Bucket):
        pass

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"http://minio.mock/presigned/{Params['Key']}"


@pytest.mark.asyncio
async def test_prd_core_document_lifecycle_smoke(client: AsyncClient, db_session, monkeypatch):
    mock_client = IntegrationMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")

    headers = await get_admin_headers(client, db_session, "prd-admin@test.com")
    sharee_headers, sharee_id = await register_user(client, "prd-sharee@test.com")

    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    workspace_id = await create_workspace(client, headers, name="PRD Acceptance Workspace")
    folder_id = await create_folder(client, headers, workspace_id, name="Cases")

    pdf_content = b"%PDF-1.4\nacceptance"
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("acceptance.pdf", io.BytesIO(pdf_content), "application/pdf")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert upload.status_code == 201, upload.text
    file_id = upload.json()["id"]

    preview = await client.get(f"/api/v1/files/{file_id}/preview", headers=headers)
    assert preview.status_code == 200
    assert preview.json()["url"] == f"/api/v1/files/{file_id}/preview/content"
    preview_content = await client.get(preview.json()["url"], headers=headers)
    assert preview_content.status_code == 200
    assert preview_content.headers["content-type"].startswith("application/pdf")
    assert preview_content.content == pdf_content

    search = await client.get("/api/v1/search", params={"q": "acceptance"}, headers=headers)
    assert search.status_code == 200
    assert any(item["id"] == file_id for item in search.json()["items"])

    share = await client.post(
        "/api/v1/permissions",
        json={
            "subject_type": "user",
            "subject_id": sharee_id,
            "resource_type": "file",
            "resource_id": file_id,
            "permission_level": "viewer",
        },
        headers=headers,
    )
    assert share.status_code == 201, share.text
    shared_info = await client.get(f"/api/v1/files/{file_id}/info", headers=sharee_headers)
    assert shared_info.status_code == 200

    metadata_field = await client.post(
        "/api/v1/metadata",
        json={"name": "Case Number", "field_type": "text", "is_required": False, "workspace_id": workspace_id},
        headers=headers,
    )
    assert metadata_field.status_code == 201, metadata_field.text
    metadata_value = await client.post(
        "/api/v1/metadata/values",
        json={"file_id": file_id, "field_id": metadata_field.json()["id"], "value": "CASE-001"},
        headers=headers,
    )
    assert metadata_value.status_code == 201, metadata_value.text

    tags = await client.post(
        f"/api/v1/tags/files/{file_id}",
        json={"file_id": file_id, "tag_name": "accepted"},
        headers=headers,
    )
    assert tags.status_code == 200, tags.text
    assert any(tag["name"] == "accepted" for tag in tags.json())

    retention = await client.post(
        "/api/v1/governance/retention",
        json={"name": "One Year", "retention_days": 365, "disposal_action": "review", "workspace_id": workspace_id},
        headers=headers,
    )
    assert retention.status_code == 201, retention.text

    hold = await client.post(
        "/api/v1/governance/legal-holds",
        json={"file_id": file_id, "reason": "acceptance test"},
        headers=headers,
    )
    assert hold.status_code == 201, hold.text
    blocked_delete = await client.delete(f"/api/v1/files/{file_id}", headers=headers)
    assert blocked_delete.status_code in {400, 409}

    version = await client.post(
        f"/api/v1/files/{file_id}/versions",
        files={"file": ("acceptance-v2.pdf", io.BytesIO(b"%PDF-1.4\nacceptance v2"), "application/pdf")},
        data={"change_note": "acceptance revision"},
        headers=headers,
    )
    assert version.status_code == 201, version.text
    versions = await client.get(f"/api/v1/files/{file_id}/versions", headers=headers)
    assert versions.status_code == 200
    first_version = next(item for item in versions.json() if item["version_number"] == 1)
    restored_version = await client.post(f"/api/v1/files/{file_id}/restore/{first_version['id']}", headers=headers)
    assert restored_version.status_code == 201, restored_version.text

    release = await client.delete(f"/api/v1/governance/legal-holds/{hold.json()['id']}", headers=headers)
    assert release.status_code == 200
    deleted = await client.delete(f"/api/v1/files/{file_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    trash = await client.get("/api/v1/files/trash", headers=headers)
    assert trash.status_code == 200
    assert any(item["id"] == file_id for item in trash.json())
    restored_file = await client.post(f"/api/v1/files/{file_id}/restore", headers=headers)
    assert restored_file.status_code == 200, restored_file.text

    report = await client.get("/api/v1/reports/usage", headers=headers)
    assert report.status_code == 200
    assert report.json()["file_count"] >= 1

    audit_export = await client.get("/api/v1/audit/export.csv", headers=headers)
    assert audit_export.status_code == 200
    assert audit_export.headers["content-type"].startswith("text/csv")


# ── Search tests ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_search_empty_query(client: AsyncClient):
    """GET /search with empty q returns empty results."""
    headers = await get_auth_headers(client, "search@test.com")
    resp = await client.get("/api/v1/search", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data


@pytest.mark.asyncio
async def test_search_by_name_returns_matching_files(client: AsyncClient, monkeypatch):
    """Search for a known filename returns that file."""
    # Set up MinIO mock (reused from test_file.py pattern)
    from unittest.mock import MagicMock

    class MockMinIOClient:
        def __init__(self):
            self._storage = {}

        def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
            self._storage[Key] = Body.read()
            return MagicMock()

        def get_object(self, Bucket, Key):
            data = self._storage.get(Key, b"")
            obj = MagicMock()
            obj.read.return_value = data
            obj.read_chunk = lambda size: [data[i:i+size] for i in range(0, len(data), size)]
            obj.close = MagicMock()
            return obj

        def head_bucket(self, Bucket):
            pass

        def create_bucket(self, Bucket):
            pass

        def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
            return f"http://minio.mock/presigned/{Params['Key']}"

    mock_client = MockMinIOClient()

    def _get_client():
        return mock_client

    def _get_bucket():
        return "docuvault"

    monkeypatch.setattr("app.api.v1.files.get_minio_client", _get_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", _get_bucket)

    headers = await get_auth_headers(client, "searchfile@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    # Upload a file
    await client.post(
        "/api/v1/files/upload",
        files={"file": ("uniquename.txt", io.BytesIO(b"content"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )

    # Search for it
    resp = await client.get("/api/v1/search", params={"q": "uniquename"}, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    names = [item["name"] for item in data["items"]]
    assert "uniquename.txt" in names


@pytest.mark.asyncio
async def test_search_no_results(client: AsyncClient):
    """Search for a non-existent term returns empty results."""
    headers = await get_auth_headers(client, "searchnull@test.com")
    resp = await client.get("/api/v1/search", params={"q": "xyzzy_nonexistent_file_12345"}, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


@pytest.mark.asyncio
async def test_search_with_sort_param(client: AsyncClient):
    """Search accepts sort= parameter without error."""
    headers = await get_auth_headers(client, "searchsort@test.com")
    resp = await client.get("/api/v1/search", params={"q": "", "sort": "name"}, headers=headers)
    assert resp.status_code == 200


# ── Trash tests ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_trash_empty_returns_empty_list(client: AsyncClient, monkeypatch):
    """GET /files/trash with no deleted files returns empty list."""
    from unittest.mock import MagicMock

    class MockMinIOClient:
        def __init__(self):
            self._storage = {}

        def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
            self._storage[Key] = Body.read()
            return MagicMock()

        def get_object(self, Bucket, Key):
            data = self._storage.get(Key, b"")
            obj = MagicMock()
            obj.read.return_value = data
            obj.read_chunk = lambda size: [data[i:i+size] for i in range(0, len(data), size)]
            obj.close = MagicMock()
            return obj

        def head_bucket(self, Bucket):
            pass

        def create_bucket(self, Bucket):
            pass

        def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
            return f"http://minio.mock/presigned/{Params['Key']}"

    mock_client = MockMinIOClient()

    def _get_client():
        return mock_client

    def _get_bucket():
        return "docuvault"

    monkeypatch.setattr("app.api.v1.files.get_minio_client", _get_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", _get_bucket)

    headers = await get_auth_headers(client, "trashempty@test.com")
    resp = await client.get("/api/v1/files/trash", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_trash_shows_deleted_file(client: AsyncClient, monkeypatch):
    """GET /files/trash returns deleted files for the current user."""
    from unittest.mock import MagicMock

    class MockMinIOClient:
        def __init__(self):
            self._storage = {}

        def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
            self._storage[Key] = Body.read()
            return MagicMock()

        def get_object(self, Bucket, Key):
            data = self._storage.get(Key, b"")
            obj = MagicMock()
            obj.read.return_value = data
            obj.read_chunk = lambda size: [data[i:i+size] for i in range(0, len(data), size)]
            obj.close = MagicMock()
            return obj

        def head_bucket(self, Bucket):
            pass

        def create_bucket(self, Bucket):
            pass

        def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
            return f"http://minio.mock/presigned/{Params['Key']}"

    mock_client = MockMinIOClient()

    def _get_client():
        return mock_client

    def _get_bucket():
        return "docuvault"

    monkeypatch.setattr("app.api.v1.files.get_minio_client", _get_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", _get_bucket)

    headers = await get_auth_headers(client, "trashtest@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    # Upload and delete
    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("trashed.txt", io.BytesIO(b"content"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]
    await client.delete(f"/api/v1/files/{file_id}", headers=headers)

    resp = await client.get("/api/v1/files/trash", headers=headers)
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) >= 1
    names = [item["name"] for item in items]
    assert "trashed.txt" in names


@pytest.mark.asyncio
async def test_trash_restore(client: AsyncClient, monkeypatch):
    """File restored via /restore disappears from trash list."""
    from unittest.mock import MagicMock

    class MockMinIOClient:
        def __init__(self):
            self._storage = {}

        def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
            self._storage[Key] = Body.read()
            return MagicMock()

        def get_object(self, Bucket, Key):
            data = self._storage.get(Key, b"")
            obj = MagicMock()
            obj.read.return_value = data
            obj.read_chunk = lambda size: [data[i:i+size] for i in range(0, len(data), size)]
            obj.close = MagicMock()
            return obj

        def head_bucket(self, Bucket):
            pass

        def create_bucket(self, Bucket):
            pass

        def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
            return f"http://minio.mock/presigned/{Params['Key']}"

    mock_client = MockMinIOClient()

    def _get_client():
        return mock_client

    def _get_bucket():
        return "docuvault"

    monkeypatch.setattr("app.api.v1.files.get_minio_client", _get_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", _get_bucket)

    headers = await get_auth_headers(client, "trashrestore@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    upload_r = await client.post(
        "/api/v1/files/upload",
        files={"file": ("restoreme.txt", io.BytesIO(b"content"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    file_id = upload_r.json()["id"]
    await client.delete(f"/api/v1/files/{file_id}", headers=headers)
    await client.post(f"/api/v1/files/{file_id}/restore", headers=headers)

    resp = await client.get("/api/v1/files/trash", headers=headers)
    items = resp.json()
    names = [item["name"] for item in items]
    assert "restoreme.txt" not in names


# ── Health endpoint tests ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    """GET /health returns status=healthy."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


@pytest.mark.asyncio
async def test_ready_endpoint(client: AsyncClient):
    """GET /ready returns a status and checks dict."""
    resp = await client.get("/ready")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data
    assert "checks" in data
    assert "db" in data["checks"]
    assert "minio" in data["checks"]


@pytest.mark.asyncio
async def test_metrics_endpoint(client: AsyncClient):
    """GET /metrics returns Prometheus-format metrics."""
    resp = await client.get("/metrics")
    assert resp.status_code == 200
    # Prometheus format is plain text with lines like "# HELP ..."
    assert b"# HELP" in resp.content or b"docuvault" in resp.content
