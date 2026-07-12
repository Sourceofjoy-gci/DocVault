"""Estate file digitisation API tests."""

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
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def create_workspace(client: AsyncClient, headers: dict, name: str = "Estate Workspace") -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": name, "type": "records"},
        headers=headers,
    )
    return resp.json()["id"]


def estate_payload(workspace_id: str) -> dict:
    return {
        "workspace_id": workspace_id,
        "estate_file_no": "E/123/2026",
        "deceased_first_names": "Nomsa Thembi",
        "deceased_surname": "Dlamini-Maseko",
        "masters_number": "E/45/2026",
        "digitisation_status": "draft",
        "metadata": {
            "file_identification": {
                "estate_file_no": "E/123/2026",
                "estate_of_late": "Nomsa Thembi Dlamini-Maseko",
                "masters_number": "E/45/2026",
                "cover_prefix": "EH",
            },
            "preliminary": {
                "death_notice_copies": 2,
                "death_notice_fee": ".25c",
            },
            "beneficiary_register": [],
            "document_index": [],
            "quality_check": {
                "physical_file_seen": "yes",
                "file_cover_captured": "yes",
            },
        },
    }


@pytest.mark.asyncio
async def test_create_estate_file_generates_identifier_folder_tree(client: AsyncClient):
    """Creating an estate record creates a DocVault folder tree keyed by primary identifiers."""
    headers = await get_auth_headers(client, "estate-create@test.com")
    workspace_id = await create_workspace(client, headers)

    response = await client.post(
        "/api/v1/estate-files",
        json=estate_payload(workspace_id),
        headers=headers,
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["estate_file_no"] == "E/123/2026"
    assert data["deceased_full_name"] == "Nomsa Thembi Dlamini-Maseko"
    assert data["folder_name"] == "E_123_2026_Nomsa_Thembi_Dlamini-Maseko"
    assert [item["name"] for item in data["folder_path"][:2]] == [
        "Estate Files",
        "E_123_2026_Nomsa_Thembi_Dlamini-Maseko",
    ]
    assert data["folder_id"] == data["folder_path"][1]["id"]
    assert set(data["scan_folders"]) >= {
        "file_cover",
        "preliminary_documents",
        "letters_of_administration",
        "accounts",
        "transfers",
        "receipts_and_payments",
        "correspondence",
        "other_documents",
    }
    assert data["duplicate_candidates"] == []


@pytest.mark.asyncio
async def test_repeated_draft_save_updates_existing_estate_file(client: AsyncClient):
    """Posting the same draft twice updates the existing record instead of creating a duplicate folder."""
    headers = await get_auth_headers(client, "estate-draft-repeat@test.com")
    workspace_id = await create_workspace(client, headers)

    first = await client.post(
        "/api/v1/estate-files",
        json=estate_payload(workspace_id),
        headers=headers,
    )
    assert first.status_code == 201, first.text

    second_payload = estate_payload(workspace_id)
    second_payload["metadata"]["preliminary"]["remarks"] = "updated on second draft save"
    second = await client.post(
        "/api/v1/estate-files",
        json=second_payload,
        headers=headers,
    )

    assert second.status_code == 200, second.text
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["folder_id"] == first.json()["folder_id"]
    assert second.json()["folder_name"] == first.json()["folder_name"]
    assert second.json()["metadata"]["preliminary"]["remarks"] == "updated on second draft save"

    list_response = await client.get(
        "/api/v1/estate-files",
        params={"workspace_id": workspace_id, "limit": 10},
        headers=headers,
    )
    assert list_response.status_code == 200, list_response.text
    assert [item["id"] for item in list_response.json()] == [first.json()["id"]]


@pytest.mark.asyncio
async def test_duplicate_estate_file_is_flagged_without_reusing_folder(client: AsyncClient):
    """Duplicate identifiers are warned about while still creating a distinct folder."""
    headers = await get_auth_headers(client, "estate-duplicate@test.com")
    workspace_id = await create_workspace(client, headers)
    first = await client.post(
        "/api/v1/estate-files",
        json=estate_payload(workspace_id),
        headers=headers,
    )
    assert first.status_code == 201, first.text

    duplicate_payload = estate_payload(workspace_id)
    duplicate_payload["deceased_first_names"] = "Nomsa / Thembi"
    duplicate_payload["deceased_surname"] = "Dlamini:Maseko"
    duplicate_payload["metadata"]["file_identification"]["estate_of_late"] = "Nomsa / Thembi Dlamini:Maseko"
    response = await client.post(
        "/api/v1/estate-files",
        json=duplicate_payload,
        headers=headers,
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert len(data["duplicate_candidates"]) == 1
    assert data["duplicate_candidates"][0]["estate_file_no"] == "E/123/2026"
    assert data["folder_name"] == "E_123_2026_Nomsa_Thembi_Dlamini_Maseko"
    assert data["folder_name"] != first.json()["folder_name"]
    assert "/" not in data["folder_name"]
    assert "\\" not in data["folder_name"]
    assert ":" not in data["folder_name"]


@pytest.mark.asyncio
async def test_estate_file_requires_primary_identifiers(client: AsyncClient):
    """Estate capture rejects submissions missing the core folder identifiers."""
    headers = await get_auth_headers(client, "estate-validation@test.com")
    workspace_id = await create_workspace(client, headers)
    payload = estate_payload(workspace_id)
    payload["estate_file_no"] = " "
    payload["deceased_surname"] = ""

    response = await client.post(
        "/api/v1/estate-files",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 422
