"""Search indexing tests."""

import io
import uuid
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select

import app.models as models
from app.services import rbac, stations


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


async def station_search_fixture(
    client: AsyncClient,
    db_session,
    *,
    names_match_query: bool,
) -> tuple[dict, list[models.FileRecord], list[models.FileRecord]]:
    owner_headers = await get_auth_headers(client, f"pagination-owner-{uuid.uuid4().hex}@test.com")
    assistant_headers = await get_auth_headers(client, f"pagination-assistant-{uuid.uuid4().hex}@test.com")
    owner_id = uuid.UUID((await client.get("/api/v1/auth/me", headers=owner_headers)).json()["id"])
    assistant_id = uuid.UUID((await client.get("/api/v1/auth/me", headers=assistant_headers)).json()["id"])
    assistant = (
        await db_session.execute(select(models.User).where(models.User.id == assistant_id))
    ).scalar_one()
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=assistant.id,
        role_slug="assistant_master",
        assigned_by=assistant.id,
    )
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])

    workspace = models.Workspace(name="Pagination search", type="records", owner_id=owner_id)
    db_session.add(workspace)
    await db_session.flush()
    mbabane_root = models.Folder(
        name="Mbabane pagination", workspace_id=workspace.id, parent_id=None, created_by_id=owner_id
    )
    siteki_root = models.Folder(
        name="Siteki pagination", workspace_id=workspace.id, parent_id=None, created_by_id=owner_id
    )
    db_session.add_all([mbabane_root, siteki_root])
    await db_session.flush()
    for root, station in ((mbabane_root, "mbabane"), (siteki_root, "siteki")):
        db_session.add(
            models.EstateFile(
                workspace_id=workspace.id,
                folder_id=root.id,
                estate_file_no=f"PAGINATION/{station}/{uuid.uuid4().hex}",
                deceased_first_names="Pagination",
                deceased_surname="Search",
                deceased_full_name="Pagination Search",
                masters_number=None,
                folder_name=root.name,
                metadata_payload={"file_identification": {"region_office": station}},
                scan_folders={},
                created_by_id=owner_id,
            )
        )

    prefix = "pagination-search" if names_match_query else "database-placeholder"
    base_time = datetime(2026, 1, 1)

    def file_record(name: str, folder_id: uuid.UUID, updated_at: datetime) -> models.FileRecord:
        return models.FileRecord(
            name=name,
            mime_type="text/plain",
            size_bytes=1,
            hash_sha256=uuid.uuid4().hex,
            folder_id=folder_id,
            uploaded_by=owner_id,
            created_at=updated_at,
            updated_at=updated_at,
        )

    inaccessible = [
        file_record(
            f"{prefix}-siteki-{index}.txt",
            siteki_root.id,
            base_time + timedelta(days=100 - index),
        )
        for index in range(11)
    ]
    accessible = [
        file_record(f"{prefix}-mbabane-newer.txt", mbabane_root.id, base_time + timedelta(days=2)),
        file_record(f"{prefix}-mbabane-older.txt", mbabane_root.id, base_time + timedelta(days=1)),
    ]
    db_session.add_all([*inaccessible, *accessible])
    await db_session.commit()
    return assistant_headers, accessible, inaccessible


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


@pytest.mark.asyncio
async def test_postgres_search_authorizes_before_pagination_and_total(
    client: AsyncClient,
    db_session,
):
    assistant_headers, accessible, _inaccessible = await station_search_fixture(
        client,
        db_session,
        names_match_query=True,
    )

    first_page = await client.get(
        "/api/v1/search",
        params={"q": "pagination-search", "page": 1, "size": 1},
        headers=assistant_headers,
    )
    second_page = await client.get(
        "/api/v1/search",
        params={"q": "pagination-search", "page": 2, "size": 1},
        headers=assistant_headers,
    )

    assert first_page.status_code == 200, first_page.text
    assert first_page.json()["total"] == 2
    assert [item["id"] for item in first_page.json()["items"]] == [str(accessible[0].id)]
    assert second_page.status_code == 200, second_page.text
    assert second_page.json()["total"] == 2
    assert [item["id"] for item in second_page.json()["items"]] == [str(accessible[1].id)]


@pytest.mark.asyncio
async def test_opensearch_fetches_authorized_page_and_accurate_total(
    client: AsyncClient,
    db_session,
    monkeypatch,
):
    assistant_headers, accessible, inaccessible = await station_search_fixture(
        client,
        db_session,
        names_match_query=False,
    )
    indexed_records = [*[inaccessible[index % len(inaccessible)] for index in range(100)], *accessible]
    indexed_results = [
        {
            "file_id": str(record.id),
            "name": f"indexed-pagination-{index}.txt",
            "mime_type": record.mime_type,
            "size_bytes": record.size_bytes,
            "folder_id": str(record.folder_id),
            "workspace_id": "indexed-workspace",
            "created_at": record.created_at.isoformat(),
            "updated_at": record.updated_at.isoformat(),
        }
        for index, record in enumerate(indexed_records)
    ]

    class SearchClient:
        def __init__(self):
            self.bodies: list[dict] = []

        async def search(self, *, index: str, body: dict):
            self.bodies.append(body)
            start = body["from"]
            results = indexed_results[start : start + body["size"]]
            return {
                "hits": {
                    "total": {"value": 100, "relation": "gte"},
                    "hits": [
                        {"_source": result, "_score": 1.0}
                        for result in results
                    ],
                }
            }

        async def close(self):
            return None

    async def skip_index_setup(_client):
        return None

    search_client = SearchClient()
    monkeypatch.setattr("app.api.v1.search.settings.OPENSEARCH_SEARCH_ENABLED", True)
    monkeypatch.setattr("app.core.opensearch.ensure_index", skip_index_setup)
    monkeypatch.setattr("app.core.opensearch.get_opensearch_client", lambda: search_client)

    response = await client.get(
        "/api/v1/search",
        params={"q": "indexed-pagination", "page": 2, "size": 1},
        headers=assistant_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["total"] == 2
    assert response.json()["total_is_exact"] is True
    assert [item["id"] for item in response.json()["items"]] == [str(accessible[1].id)]
    assert all(body["track_total_hits"] is True for body in search_client.bodies)


@pytest.mark.asyncio
async def test_opensearch_authorization_scan_is_bounded_and_marks_lower_bound(
    client: AsyncClient,
    monkeypatch,
):
    headers = await get_auth_headers(client, "bounded-opensearch@test.com")

    class SearchClient:
        def __init__(self):
            self.bodies: list[dict] = []

        async def search(self, *, index: str, body: dict):
            self.bodies.append(body)
            start = body["from"]
            hits = []
            if start < 2000:
                hits = [
                    {
                        "_source": {
                            "file_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"bounded-{index}")),
                            "name": f"bounded-{index}.txt",
                            "mime_type": "text/plain",
                            "size_bytes": 1,
                            "folder_id": str(uuid.uuid4()),
                            "workspace_id": str(uuid.uuid4()),
                            "created_at": datetime(2026, 1, 1).isoformat(),
                            "updated_at": datetime(2026, 1, 1).isoformat(),
                        },
                        "_score": 1.0,
                    }
                    for index in range(start, start + body["size"])
                ]
            return {
                "hits": {
                    "total": {"value": 2000, "relation": "gte"},
                    "hits": hits,
                }
            }

        async def close(self):
            return None

    async def skip_index_setup(_client):
        return None

    search_client = SearchClient()
    monkeypatch.setattr("app.api.v1.search.settings.OPENSEARCH_SEARCH_ENABLED", True)
    monkeypatch.setattr("app.core.opensearch.ensure_index", skip_index_setup)
    monkeypatch.setattr("app.core.opensearch.get_opensearch_client", lambda: search_client)

    response = await client.get(
        "/api/v1/search",
        params={"q": "bounded", "size": 20},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert len(search_client.bodies) <= 10
    assert response.json()["total_is_exact"] is False
