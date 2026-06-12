"""Barcode and QR support tests."""

import io
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient


class MockMinIOClient:
    def __init__(self):
        self._storage: dict[str, bytes] = {}
        self._buckets: set[str] = set()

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

    def head_bucket(self, Bucket):
        if Bucket not in self._buckets:
            raise Exception("Bucket does not exist")

    def create_bucket(self, Bucket):
        self._buckets.add(Bucket)

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"http://minio.mock/presigned/{Params['Key']}?expires={ExpiresIn}"


@pytest.fixture
def mock_minio(monkeypatch):
    mock_client = MockMinIOClient()
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: mock_client)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    return mock_client


async def auth_headers(client: AsyncClient, email: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "Barcode User"},
    )
    response = await client.post(
        "/api/v1/auth/login",
        params={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def create_file(client: AsyncClient, headers: dict, name: str = "scan.pdf") -> str:
    workspace = await client.post(
        "/api/v1/workspaces",
        json={"name": f"Barcode {name}", "type": "records"},
        headers=headers,
    )
    folder = await client.post(
        "/api/v1/folders",
        json={"name": "Scans", "workspace_id": workspace.json()["id"]},
        headers=headers,
    )
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": (name, io.BytesIO(b"barcode scan content"), "application/pdf")},
        data={"folder_id": folder.json()["id"]},
        headers=headers,
    )
    assert upload.status_code == 201, upload.text
    return upload.json()["id"]


@pytest.mark.asyncio
async def test_assign_barcode_generates_qr_and_lookup(client: AsyncClient, mock_minio):
    headers = await auth_headers(client, "barcode-owner@test.com")
    file_id = await create_file(client, headers)

    assign = await client.post(
        f"/api/v1/files/{file_id}/barcode",
        json={"value": "REF-2026-0001", "format": "qr"},
        headers=headers,
    )

    assert assign.status_code == 200, assign.text
    data = assign.json()
    assert data["file_id"] == file_id
    assert data["barcode_value"] == "REF-2026-0001"
    assert data["barcode_format"] == "qr"
    assert data["qr_svg"].startswith("<svg")
    assert "REF-2026-0001" in data["qr_svg"]

    info = await client.get(f"/api/v1/files/{file_id}/info", headers=headers)
    assert info.status_code == 200
    assert info.json()["barcode_value"] == "REF-2026-0001"
    assert info.json()["barcode_format"] == "qr"

    lookup = await client.get("/api/v1/files/barcode/REF-2026-0001", headers=headers)
    assert lookup.status_code == 200, lookup.text
    assert lookup.json()["id"] == file_id


@pytest.mark.asyncio
async def test_duplicate_barcode_value_is_rejected(client: AsyncClient, mock_minio):
    headers = await auth_headers(client, "barcode-duplicate@test.com")
    first_id = await create_file(client, headers, "first.pdf")
    second_id = await create_file(client, headers, "second.pdf")

    first = await client.post(
        f"/api/v1/files/{first_id}/barcode",
        json={"value": "REF-DUPLICATE", "format": "code128"},
        headers=headers,
    )
    assert first.status_code == 200, first.text

    second = await client.post(
        f"/api/v1/files/{second_id}/barcode",
        json={"value": "REF-DUPLICATE", "format": "code128"},
        headers=headers,
    )

    assert second.status_code == 409


@pytest.mark.asyncio
async def test_barcode_lookup_respects_file_permissions(client: AsyncClient, mock_minio):
    owner_headers = await auth_headers(client, "barcode-private-owner@test.com")
    file_id = await create_file(client, owner_headers, "private.pdf")
    assign = await client.post(
        f"/api/v1/files/{file_id}/barcode",
        json={"value": "REF-PRIVATE", "format": "qr"},
        headers=owner_headers,
    )
    assert assign.status_code == 200, assign.text

    other_headers = await auth_headers(client, "barcode-private-other@test.com")
    lookup = await client.get("/api/v1/files/barcode/REF-PRIVATE", headers=other_headers)

    assert lookup.status_code == 404
