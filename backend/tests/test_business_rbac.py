"""Business RBAC tests for estate digitisation."""

import uuid
from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models as models
from app.services import rbac
from app.services import stations


def test_system_administrator_role_includes_only_technical_permissions():
    assert rbac.ROLE_PERMISSION_KEYS["system_administrator"] == {
        "users.view",
        "users.create",
        "users.edit",
        "users.deactivate",
        "users.delete",
        "roles.assign",
        "roles.manage",
        "audit.view",
        "settings.manage",
        "reports.access_control",
    }


def test_station_catalog_normalizes_display_variants():
    assert stations.normalize_station_id(" Pigg’s Peak ") == "piggs_peak"
    assert stations.normalize_station_id("PIGG'S_PEAK") == "piggs_peak"
    assert stations.normalize_station_id("Nhlangano") == "nhlangano"
    assert stations.normalize_station_id("") is None
    assert stations.normalize_station_id("unknown office") is None


@pytest.mark.asyncio
async def test_replace_station_assignments_is_multi_value_and_idempotent(db_session):
    user = models.User(
        email="station-target@test.com",
        password_hash="not-used",
        display_name="Station Target",
        role="viewer",
    )
    db_session.add(user)
    await db_session.flush()
    previous, current = await stations.replace_station_assignments(
        db_session, user.id, ["mbabane", "piggs_peak", "mbabane"]
    )
    assert previous == set()
    assert current == {"mbabane", "piggs_peak"}
    assert await stations.assigned_station_ids(db_session, user.id) == current
    previous, current = await stations.replace_station_assignments(
        db_session, user.id, ["piggs_peak"]
    )
    assert previous == {"mbabane", "piggs_peak"}
    assert current == {"piggs_peak"}


@pytest.mark.asyncio
async def test_station_catalog_requires_authentication_and_returns_labels(client: AsyncClient):
    unauthenticated = await client.get("/api/v1/rbac/stations")
    headers, _user_id = await register_and_login(client, "station-catalog@test.com")
    authenticated = await client.get("/api/v1/rbac/stations", headers=headers)

    assert unauthenticated.status_code == 401
    assert authenticated.status_code == 200, authenticated.text
    assert authenticated.json() == [
        {"id": station.slug, "label": station.label}
        for station in stations.STATIONS
    ]


@pytest.mark.asyncio
async def test_station_assignments_require_roles_assign_permission(client: AsyncClient):
    requester_headers, _requester_id = await register_and_login(client, "station-requester@test.com")
    _target_headers, target_id = await register_and_login(client, "station-request-target@test.com")

    response = await client.put(
        f"/api/v1/rbac/users/{target_id}/stations",
        json={"station_ids": ["mbabane"]},
        headers=requester_headers,
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_system_admin_replaces_multiple_user_stations(client, db_session):
    admin_headers, _ = await register_and_login(client, "station-admin@test.com")
    await set_legacy_role(db_session, "station-admin@test.com", "admin")
    _target_headers, target_id = await register_and_login(client, "assistant-stations@test.com")
    await stations.replace_station_assignments(db_session, uuid.UUID(target_id), ["siteki"])
    await db_session.commit()

    response = await client.put(
        f"/api/v1/rbac/users/{target_id}/stations",
        json={"station_ids": ["mbabane", "piggs_peak"]},
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "user_id": target_id,
        "station_ids": ["mbabane", "piggs_peak"],
        "stations": [
            {"id": "mbabane", "label": "Mbabane"},
            {"id": "piggs_peak", "label": "Pigg's Peak"},
        ],
    }
    users = await client.get("/api/v1/users", headers=admin_headers)
    assert users.status_code == 200, users.text
    target = next(item for item in users.json()["users"] if item["id"] == target_id)
    assert target["station_ids"] == ["mbabane", "piggs_peak"]
    assert target["stations"] == response.json()["stations"]
    audit_result = await db_session.execute(
        select(models.AuditEntry).where(
            models.AuditEntry.action == "station.assignments_replaced",
            models.AuditEntry.resource_id == uuid.UUID(target_id),
        )
    )
    audit_entry = audit_result.scalar_one()
    assert audit_entry.metadata_["previous_stations"] == ["siteki"]
    assert audit_entry.metadata_["current_stations"] == ["mbabane", "piggs_peak"]


@pytest.mark.asyncio
async def test_station_assignments_reject_unknown_station_and_target(client, db_session):
    admin_headers, _ = await register_and_login(client, "station-validation-admin@test.com")
    await set_legacy_role(db_session, "station-validation-admin@test.com", "admin")
    _target_headers, target_id = await register_and_login(client, "station-validation-target@test.com")

    unknown_station = await client.put(
        f"/api/v1/rbac/users/{target_id}/stations",
        json={"station_ids": ["unknown-station"]},
        headers=admin_headers,
    )
    unknown_target = await client.put(
        f"/api/v1/rbac/users/{uuid.uuid4()}/stations",
        json={"station_ids": ["mbabane"]},
        headers=admin_headers,
    )

    assert unknown_station.status_code == 422
    assert unknown_target.status_code == 404


@pytest.mark.asyncio
async def test_custom_role_permission_revocation_survives_default_ensure(db_session: AsyncSession):
    await rbac.ensure_default_rbac(db_session)
    await rbac.replace_role_permissions(
        db_session,
        role_slug="assistant_master",
        permission_keys=["file.view"],
    )
    await db_session.commit()

    await rbac.ensure_default_rbac(db_session)
    role_result = await db_session.execute(
        select(models.Role).where(models.Role.slug == "assistant_master")
    )
    role = role_result.scalar_one()
    grant_result = await db_session.execute(
        select(models.Permission.permission_key)
        .join(models.RolePermission, models.RolePermission.permission_id == models.Permission.id)
        .where(models.RolePermission.role_id == role.id)
    )

    assert set(grant_result.scalars().all()) == {"file.view"}


async def register_and_login(
    client: AsyncClient,
    email: str,
    password: str = "password123",
) -> tuple[dict, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": email.split("@")[0]},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me_resp = await client.get("/api/v1/auth/me", headers=headers)
    return headers, me_resp.json()["id"]


async def set_legacy_role(db: AsyncSession, email: str, role: str) -> None:
    result = await db.execute(select(models.User).where(models.User.email == email))
    user = result.scalar_one()
    user.role = role
    await db.commit()


async def create_workspace(client: AsyncClient, headers: dict, name: str = "Estate Workspace") -> str:
    resp = await client.post(
        "/api/v1/workspaces",
        json={"name": name, "type": "records"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def estate_payload(workspace_id: str) -> dict:
    return {
        "workspace_id": workspace_id,
        "estate_file_no": "RBAC/123/2026",
        "deceased_first_names": "Thandi",
        "deceased_surname": "Mamba",
        "masters_number": "M/123/2026",
        "digitisation_status": "draft",
        "metadata": {
            "file_identification": {
                "estate_file_no": "RBAC/123/2026",
                "estate_of_late": "Thandi Mamba",
                "physical_file_location": "Registry A",
            },
            "quality_check": {
                "physical_file_seen": "yes",
                "file_cover_captured": "yes",
            },
        },
    }


async def assign_role(
    client: AsyncClient,
    admin_headers: dict,
    user_id: str,
    role_slug: str,
) -> None:
    response = await client.post(
        f"/api/v1/rbac/users/{user_id}/roles",
        json={"role_slug": role_slug},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_default_business_roles_and_permissions_are_exposed(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_email = "rbac-admin-list@test.com"
    admin_headers, _admin_id = await register_and_login(client, admin_email)
    await set_legacy_role(db_session, admin_email, "admin")

    roles_resp = await client.get("/api/v1/rbac/roles", headers=admin_headers)
    permissions_resp = await client.get("/api/v1/rbac/permissions", headers=admin_headers)
    matrix_resp = await client.get("/api/v1/rbac/matrix", headers=admin_headers)

    assert roles_resp.status_code == 200, roles_resp.text
    assert permissions_resp.status_code == 200, permissions_resp.text
    assert matrix_resp.status_code == 200, matrix_resp.text
    role_slugs = {role["slug"] for role in roles_resp.json()}
    assert {
        "master",
        "deputy_master",
        "assistant_master",
        "records_clerk",
        "estate_examiner",
        "system_administrator",
        "data_capture_officer",
    } <= role_slugs
    permission_keys = {permission["permission_key"] for permission in permissions_resp.json()}
    assert {"file.verify", "roles.assign", "reports.export", "physical_file.update_movement"} <= permission_keys
    assert matrix_resp.json()["data_capture_officer"]["file.verify"] is False
    assert matrix_resp.json()["system_administrator"]["file.edit.draft"] is False
    assert matrix_resp.json()["system_administrator"]["roles.assign"] is True


@pytest.mark.asyncio
async def test_data_capture_officer_can_edit_draft_but_cannot_verify_own_record(
    client: AsyncClient,
):
    headers, _user_id = await register_and_login(client, "rbac-capture@test.com")
    workspace_id = await create_workspace(client, headers)
    create_resp = await client.post("/api/v1/estate-files", json=estate_payload(workspace_id), headers=headers)
    assert create_resp.status_code == 201, create_resp.text
    estate_file_id = create_resp.json()["id"]

    update_resp = await client.patch(
        f"/api/v1/estate-files/{estate_file_id}",
        json={"metadata": {**create_resp.json()["metadata"], "capture_note": "updated draft"}},
        headers=headers,
    )
    verify_resp = await client.post(
        f"/api/v1/estate-files/{estate_file_id}/verify",
        json={"remarks": "Looks complete"},
        headers=headers,
    )

    assert update_resp.status_code == 200, update_resp.text
    assert verify_resp.status_code == 403
    assert "cannot verify" in verify_resp.text.lower()


@pytest.mark.asyncio
async def test_capture_creator_can_edit_captured_record_before_verification(
    client: AsyncClient,
):
    headers, _user_id = await register_and_login(client, "rbac-captured-edit-owner@test.com")
    workspace_id = await create_workspace(client, headers, "Captured edit workspace")
    payload = estate_payload(workspace_id)
    payload["digitisation_status"] = "captured"
    create_resp = await client.post("/api/v1/estate-files", json=payload, headers=headers)
    assert create_resp.status_code == 201, create_resp.text
    estate_file_id = create_resp.json()["id"]

    updated_metadata = {
        **create_resp.json()["metadata"],
        "capture_note": "Corrected after marking capture complete",
    }
    update_resp = await client.patch(
        f"/api/v1/estate-files/{estate_file_id}",
        json={"estate_file_no": "RBAC/124/2026", "metadata": updated_metadata},
        headers=headers,
    )

    assert update_resp.status_code == 200, update_resp.text
    assert update_resp.json()["estate_file_no"] == "RBAC/124/2026"
    assert update_resp.json()["metadata"]["capture_note"] == "Corrected after marking capture complete"


@pytest.mark.asyncio
async def test_capture_creator_can_edit_submitted_record_before_verification(
    client: AsyncClient,
):
    headers, _user_id = await register_and_login(client, "rbac-submitted-edit-owner@test.com")
    workspace_id = await create_workspace(client, headers, "Submitted edit workspace")
    payload = estate_payload(workspace_id)
    payload["digitisation_status"] = "submitted_quality_check"
    create_resp = await client.post("/api/v1/estate-files", json=payload, headers=headers)
    assert create_resp.status_code == 201, create_resp.text
    estate_file_id = create_resp.json()["id"]

    updated_metadata = {
        **create_resp.json()["metadata"],
        "capture_note": "Corrected after quality check submission",
    }
    update_resp = await client.patch(
        f"/api/v1/estate-files/{estate_file_id}",
        json={"metadata": updated_metadata},
        headers=headers,
    )

    assert update_resp.status_code == 200, update_resp.text
    assert update_resp.json()["metadata"]["capture_note"] == "Corrected after quality check submission"


@pytest.mark.asyncio
async def test_capture_officer_cannot_edit_another_users_captured_record(
    client: AsyncClient,
):
    owner_headers, _owner_id = await register_and_login(client, "rbac-captured-owner@test.com")
    workspace_id = await create_workspace(client, owner_headers, "Captured owner workspace")
    payload = estate_payload(workspace_id)
    payload["digitisation_status"] = "captured"
    create_resp = await client.post("/api/v1/estate-files", json=payload, headers=owner_headers)
    assert create_resp.status_code == 201, create_resp.text
    estate_file_id = create_resp.json()["id"]

    other_headers, _other_id = await register_and_login(client, "rbac-captured-other@test.com")
    update_resp = await client.patch(
        f"/api/v1/estate-files/{estate_file_id}",
        json={"metadata": {**create_resp.json()["metadata"], "capture_note": "Unauthorized edit"}},
        headers=other_headers,
    )

    assert update_resp.status_code == 403


@pytest.mark.asyncio
async def test_capture_creator_cannot_edit_verified_record(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_email = "rbac-verified-lock-admin@test.com"
    admin_headers, admin_id = await register_and_login(client, admin_email)
    await set_legacy_role(db_session, admin_email, "admin")
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=uuid.UUID(admin_id),
        role_slug="assistant_master",
        assigned_by=uuid.UUID(admin_id),
    )
    await db_session.commit()
    capture_headers, _capture_id = await register_and_login(client, "rbac-verified-lock-owner@test.com")
    workspace_id = await create_workspace(client, capture_headers, "Verified lock workspace")
    payload = estate_payload(workspace_id)
    payload["digitisation_status"] = "submitted_quality_check"
    create_resp = await client.post("/api/v1/estate-files", json=payload, headers=capture_headers)
    assert create_resp.status_code == 201, create_resp.text
    estate_file_id = create_resp.json()["id"]
    estate_result = await db_session.execute(
        select(models.EstateFile).where(models.EstateFile.id == uuid.UUID(estate_file_id))
    )
    estate_result.scalar_one().assigned_to_id = uuid.UUID(admin_id)
    await db_session.commit()

    verify_resp = await client.post(
        f"/api/v1/estate-files/{estate_file_id}/verify",
        json={"remarks": "Verified by administrator"},
        headers=admin_headers,
    )
    update_resp = await client.patch(
        f"/api/v1/estate-files/{estate_file_id}",
        json={"metadata": {**create_resp.json()["metadata"], "capture_note": "Edit after verification"}},
        headers=capture_headers,
    )

    assert verify_resp.status_code == 200, verify_resp.text
    assert update_resp.status_code == 403


@pytest.mark.asyncio
async def test_system_administrator_can_assign_roles_but_cannot_edit_estate_content(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_email = "rbac-admin-assign@test.com"
    admin_headers, _admin_id = await register_and_login(client, admin_email)
    await set_legacy_role(db_session, admin_email, "admin")
    capture_headers, capture_id = await register_and_login(client, "rbac-capture-owner@test.com")
    workspace_id = await create_workspace(client, capture_headers)
    create_resp = await client.post("/api/v1/estate-files", json=estate_payload(workspace_id), headers=capture_headers)
    estate_file_id = create_resp.json()["id"]

    assign_resp = await client.post(
        f"/api/v1/rbac/users/{capture_id}/roles",
        json={"role_slug": "records_clerk"},
        headers=admin_headers,
    )
    admin_edit_resp = await client.patch(
        f"/api/v1/estate-files/{estate_file_id}",
        json={"metadata": {"file_identification": {"estate_of_late": "Changed by admin"}}},
        headers=admin_headers,
    )

    assert assign_resp.status_code == 200, assign_resp.text
    assert admin_edit_resp.status_code == 403, admin_edit_resp.text


@pytest.mark.asyncio
async def test_blank_station_estate_visibility_keeps_operational_and_global_view_scope(
    client: AsyncClient,
    db_session: AsyncSession,
):
    creator_headers, creator_id = await register_and_login(client, "blank-station-creator@test.com")
    assigned_headers, assigned_id = await register_and_login(client, "blank-station-assigned@test.com")
    assistant_headers, assistant_id = await register_and_login(client, "blank-station-assistant@test.com")
    global_users: list[tuple[str, dict]] = []
    for role_slug in ("system_administrator", "master", "deputy_master"):
        headers, user_id = await register_and_login(client, f"blank-station-{role_slug}@test.com")
        user = (
            await db_session.execute(select(models.User).where(models.User.id == uuid.UUID(user_id)))
        ).scalar_one()
        await rbac.assign_role_to_user(
            db_session,
            target_user_id=user.id,
            role_slug=role_slug,
            assigned_by=user.id,
        )
        global_users.append((role_slug, headers))

    assigned_user = (
        await db_session.execute(select(models.User).where(models.User.id == uuid.UUID(assigned_id)))
    ).scalar_one()
    assistant_user = (
        await db_session.execute(select(models.User).where(models.User.id == uuid.UUID(assistant_id)))
    ).scalar_one()
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=assigned_user.id,
        role_slug="records_clerk",
        assigned_by=assigned_user.id,
    )
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=assistant_user.id,
        role_slug="assistant_master",
        assigned_by=assistant_user.id,
    )
    await stations.replace_station_assignments(db_session, assistant_user.id, ["mbabane"])

    workspace = models.Workspace(
        name="Blank station estate workspace",
        type="records",
        owner_id=uuid.UUID(creator_id),
    )
    db_session.add(workspace)
    await db_session.flush()
    folder = models.Folder(
        name="Blank station estate",
        workspace_id=workspace.id,
        parent_id=None,
        created_by_id=uuid.UUID(creator_id),
    )
    db_session.add(folder)
    await db_session.flush()
    estate_file = models.EstateFile(
        workspace_id=workspace.id,
        folder_id=folder.id,
        estate_file_no="BLANK/1/2026",
        deceased_first_names="Blank",
        deceased_surname="Station",
        deceased_full_name="Blank Station",
        masters_number=None,
        folder_name=folder.name,
        metadata_payload={"file_identification": {"region_office": ""}},
        scan_folders={},
        created_by_id=uuid.UUID(creator_id),
        assigned_to_id=uuid.UUID(assigned_id),
    )
    db_session.add(estate_file)
    await db_session.commit()

    for label, headers in [
        ("creator", creator_headers),
        ("assigned", assigned_headers),
        *global_users,
    ]:
        details = await client.get(f"/api/v1/estate-files/{estate_file.id}", headers=headers)
        listing = await client.get("/api/v1/estate-files", headers=headers)
        assert details.status_code == 200, (label, details.text)
        assert str(estate_file.id) in {item["id"] for item in listing.json()}

    assistant_details = await client.get(
        f"/api/v1/estate-files/{estate_file.id}", headers=assistant_headers
    )
    assistant_listing = await client.get("/api/v1/estate-files", headers=assistant_headers)
    assert assistant_details.status_code == 404
    assert str(estate_file.id) not in {item["id"] for item in assistant_listing.json()}


@pytest.mark.asyncio
async def test_estate_visibility_filters_station_scope_before_limit(
    client: AsyncClient,
    db_session: AsyncSession,
):
    _owner_headers, owner_id = await register_and_login(client, "estate-limit-owner@test.com")
    assistant_headers, assistant_id = await register_and_login(client, "estate-limit-assistant@test.com")
    assistant = (
        await db_session.execute(select(models.User).where(models.User.id == uuid.UUID(assistant_id)))
    ).scalar_one()
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=assistant.id,
        role_slug="assistant_master",
        assigned_by=assistant.id,
    )
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])

    workspace = models.Workspace(
        name="Estate visibility limit",
        type="records",
        owner_id=uuid.UUID(owner_id),
    )
    db_session.add(workspace)
    await db_session.flush()
    base_time = datetime(2026, 1, 1)

    async def estate_record(station: str, sequence: int, created_at: datetime):
        folder = models.Folder(
            name=f"Estate {station} {sequence}",
            workspace_id=workspace.id,
            parent_id=None,
            created_by_id=uuid.UUID(owner_id),
        )
        db_session.add(folder)
        await db_session.flush()
        record = models.EstateFile(
            workspace_id=workspace.id,
            folder_id=folder.id,
            estate_file_no=f"LIMIT/{station}/{sequence}",
            deceased_first_names="Estate",
            deceased_surname="Pagination",
            deceased_full_name="Estate Pagination",
            masters_number=None,
            folder_name=folder.name,
            metadata_payload={"file_identification": {"region_office": station}},
            scan_folders={},
            created_by_id=uuid.UUID(owner_id),
            created_at=created_at,
            updated_at=created_at,
        )
        db_session.add(record)
        return record

    for sequence in range(3):
        await estate_record("siteki", sequence, base_time + timedelta(days=10 - sequence))
    mbabane_record = await estate_record("mbabane", 1, base_time + timedelta(days=1))
    await db_session.commit()

    response = await client.get(
        "/api/v1/estate-files",
        params={"limit": 1},
        headers=assistant_headers,
    )

    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()] == [str(mbabane_record.id)]


@pytest.mark.asyncio
async def test_records_clerk_can_update_physical_movement_but_cannot_verify(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_email = "rbac-admin-records@test.com"
    admin_headers, _admin_id = await register_and_login(client, admin_email)
    await set_legacy_role(db_session, admin_email, "admin")
    clerk_headers, clerk_id = await register_and_login(client, "rbac-records-clerk@test.com")
    await assign_role(client, admin_headers, clerk_id, "records_clerk")
    workspace_id = await create_workspace(client, clerk_headers)
    create_resp = await client.post("/api/v1/estate-files", json=estate_payload(workspace_id), headers=clerk_headers)
    estate_file_id = create_resp.json()["id"]

    movement_resp = await client.post(
        f"/api/v1/estate-files/{estate_file_id}/physical-movement",
        json={
            "movement_status": "removed",
            "physical_file_location": "Digitisation desk 4",
            "comment": "Issued for scanning",
        },
        headers=clerk_headers,
    )
    verify_resp = await client.post(
        f"/api/v1/estate-files/{estate_file_id}/verify",
        json={"remarks": "Registry check complete"},
        headers=clerk_headers,
    )

    assert movement_resp.status_code == 200, movement_resp.text
    assert movement_resp.json()["metadata"]["physical_file_movement"]["movement_status"] == "removed"
    assert verify_resp.status_code == 403
