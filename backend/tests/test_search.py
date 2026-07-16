"""Search indexing tests."""

import io
import uuid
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
        params={"email": email, "password": password},
    )
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


async def create_workspace(client: AsyncClient, headers: dict) -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": "Search Workspace", "type": "personal"},
        headers=headers,
    )
    return resp.json()["id"]


async def create_folder(client: AsyncClient, headers: dict, ws_id: str) -> str:
    resp = await client.post(
        "/api/v1/folders",
        json={"name": "Search Folder", "workspace_id": ws_id},
        headers=headers,
    )
    return resp.json()["id"]


async def upload_file(client: AsyncClient, headers: dict, folder_id: str, name: str, content: bytes = b"body") -> dict:
    resp = await client.post(
        "/api/v1/files/upload",
        files={"file": (name, io.BytesIO(content), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    return resp.json()


class MockMinIOClient:
    def __init__(self):
        self._storage: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        self._storage[Key] = Body.read()
        return MagicMock()

    def get_object(self, Bucket, Key):
        data = self._storage.get(Key, b"")
        body = MagicMock()
        body.read.return_value = data
        body.close = MagicMock()
        return {"Body": body}


def test_extract_text_content_reads_and_closes_boto3_body():
    """Text indexing follows boto3's get_object response contract."""
    from app.services.search_index import _extract_text_content

    body = MagicMock()
    body.read.return_value = b"alpha needle body"
    storage_client = MagicMock()
    storage_client.get_object.return_value = {"Body": body}

    content = _extract_text_content(
        "text/plain",
        "files/alpha.txt",
        storage_client,
        "docuvault",
    )

    assert content == "alpha needle body"
    body.close.assert_called_once_with()


@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return mock_client


@pytest.mark.asyncio
async def test_upload_queues_indexing_task(client: AsyncClient, mock_minio, monkeypatch):
    """Uploading a file queues indexing for the created current version."""
    queued: list[str] = []

    class StubTask:
        @staticmethod
        def delay(version_id: str):
            queued.append(version_id)

    monkeypatch.setattr("app.api.v1.files.task_index_file", StubTask)
    headers = await get_auth_headers(client, "search-queue@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("queued.txt", io.BytesIO(b"queued content"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )

    assert response.status_code == 201, response.text
    assert queued == [response.json()["current_version_id"]]


@pytest.mark.asyncio
async def test_index_document_includes_text_content(client: AsyncClient, db_session, mock_minio):
    """Search indexing reads text file content from storage for full-text search."""
    from app.services.search_index import build_file_index_document

    headers = await get_auth_headers(client, "search-content@test.com")
    ws_id = await create_workspace(client, headers)
    folder_id = await create_folder(client, headers, ws_id)

    response = await client.post(
        "/api/v1/files/upload",
        files={"file": ("content.txt", io.BytesIO(b"alpha needle body"), "text/plain")},
        data={"folder_id": folder_id},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    version_id = uuid.UUID(response.json()["current_version_id"])

    document = await build_file_index_document(
        db_session,
        version_id,
        storage_client=mock_minio,
        bucket="docuvault",
    )

    assert document["file_id"] == response.json()["id"]
    assert document["workspace_id"] == ws_id
    assert document["content"] == "alpha needle body"


@pytest.mark.asyncio
async def test_saved_search_crud(client: AsyncClient):
    """Users can create, list, update, and delete saved searches."""
    headers = await get_auth_headers(client, "saved-search@test.com")

    create = await client.post(
        "/api/v1/search/saved",
        json={"name": "Contracts", "query": "contract", "filters": {"type": "text/plain"}},
        headers=headers,
    )
    assert create.status_code == 201, create.text
    saved = create.json()

    listed = await client.get("/api/v1/search/saved", headers=headers)
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == ["Contracts"]

    updated = await client.patch(
        f"/api/v1/search/saved/{saved['id']}",
        json={"name": "Updated contracts"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Updated contracts"

    deleted = await client.delete(f"/api/v1/search/saved/{saved['id']}", headers=headers)
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_search_owner_filter(client: AsyncClient, mock_minio):
    """Advanced search owner filter restricts results to that uploader."""
    owner_headers = await get_auth_headers(client, "owner-filter@test.com")
    other_headers = await get_auth_headers(client, "other-filter@test.com")
    owner_me = await client.get("/api/v1/auth/me", headers=owner_headers)
    other_me = await client.get("/api/v1/auth/me", headers=other_headers)
    ws_id = await create_workspace(client, owner_headers)
    folder_id = await create_folder(client, owner_headers, ws_id)
    await upload_file(client, owner_headers, folder_id, "owner-filter.txt")

    response = await client.get(
        "/api/v1/search",
        params={"q": "filter", "owner": other_me.json()["id"]},
        headers=owner_headers,
    )
    assert response.status_code == 200
    assert response.json()["total"] == 0

    response = await client.get(
        "/api/v1/search",
        params={"q": "filter", "owner": owner_me.json()["id"]},
        headers=owner_headers,
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
