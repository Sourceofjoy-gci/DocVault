"""Action-aware document access policy tests."""

from __future__ import annotations

import io
import uuid
from datetime import datetime

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import event, select

import app.models as models
from app.services import permissions, rbac, stations


class _RoleActionStorage:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentLength, ContentType):
        self.objects[Key] = Body.read()

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects.get(Key, b"role-action-file"))}


async def _register_and_login(client: AsyncClient, email: str) -> tuple[dict, uuid.UUID]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@", 1)[0]},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    me = await client.get("/api/v1/auth/me", headers=headers)
    return headers, uuid.UUID(me.json()["id"])


async def _user(db_session, email: str, *, role: str = "viewer"):
    user = models.User(
        email=email,
        password_hash="not-used",
        display_name=email.split("@", 1)[0],
        role=role,
    )
    db_session.add(user)
    await db_session.flush()
    return user


async def _assign_role(db_session, user, role_slug: str) -> None:
    await rbac.ensure_default_rbac(db_session)
    role = (
        await db_session.execute(select(models.Role).where(models.Role.slug == role_slug))
    ).scalar_one()
    db_session.add(models.UserRole(user_id=user.id, role_id=role.id, assigned_by=user.id))
    await db_session.flush()


async def _document_fixture(db_session):
    owner = await _user(db_session, f"document-owner-{uuid.uuid4().hex}@test.com", role="editor")
    workspace = models.Workspace(name="Estate records", type="records", owner_id=owner.id)
    db_session.add(workspace)
    await db_session.flush()

    estate_container = models.Folder(
        name="Estate files", parent_id=None, workspace_id=workspace.id, created_by_id=owner.id
    )
    generic_folder = models.Folder(
        name="General uploads", parent_id=None, workspace_id=workspace.id, created_by_id=owner.id
    )
    db_session.add_all([estate_container, generic_folder])
    await db_session.flush()
    mbabane_root = models.Folder(
        name="Mbabane estate", parent_id=estate_container.id, workspace_id=workspace.id, created_by_id=owner.id
    )
    siteki_root = models.Folder(
        name="Siteki estate", parent_id=estate_container.id, workspace_id=workspace.id, created_by_id=owner.id
    )
    db_session.add_all([mbabane_root, siteki_root])
    await db_session.flush()

    mbabane_nested = models.Folder(
        name="Scans", parent_id=mbabane_root.id, workspace_id=workspace.id, created_by_id=owner.id
    )
    db_session.add(mbabane_nested)
    await db_session.flush()

    for root, station in ((mbabane_root, "mbabane"), (siteki_root, "siteki")):
        db_session.add(
            models.EstateFile(
                workspace_id=workspace.id,
                folder_id=root.id,
                estate_file_no=f"POLICY/{station}",
                deceased_first_names="Test",
                deceased_surname="Estate",
                deceased_full_name="Test Estate",
                masters_number=None,
                folder_name=root.name,
                metadata_payload={"file_identification": {"region_office": station}},
                scan_folders={},
                created_by_id=owner.id,
            )
        )

    def file_record(name: str, folder_id: uuid.UUID):
        return models.FileRecord(
            name=name,
            mime_type="text/plain",
            size_bytes=1,
            hash_sha256=uuid.uuid4().hex,
            folder_id=folder_id,
            uploaded_by=owner.id,
        )

    mbabane_file = file_record("mbabane.txt", mbabane_nested.id)
    siteki_file = file_record("siteki.txt", siteki_root.id)
    generic_file = file_record("general.txt", generic_folder.id)
    estate_container_file = file_record("estate-container.txt", estate_container.id)
    db_session.add_all([mbabane_file, siteki_file, generic_file, estate_container_file])
    await db_session.flush()
    return {
        "owner": owner,
        "workspace": workspace,
        "estate_container": estate_container,
        "generic_folder": generic_folder,
        "mbabane_root": mbabane_root,
        "mbabane_nested": mbabane_nested,
        "siteki_root": siteki_root,
        "mbabane_file": mbabane_file,
        "siteki_file": siteki_file,
        "generic_file": generic_file,
        "estate_container_file": estate_container_file,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("role_slug", ["system_administrator", "master", "deputy_master"])
async def test_global_document_roles_receive_only_their_automatic_actions(db_session, role_slug):
    resources = await _document_fixture(db_session)
    user = await _user(db_session, f"{role_slug}@test.com")
    await _assign_role(db_session, user, role_slug)

    assert await permissions.can_perform_action(db_session, user, "file", resources["generic_file"].id, "share")
    assert not await permissions.can_perform_action(db_session, user, "folder", resources["generic_folder"].id, "upload_new")
    assert not await permissions.can_perform_action(db_session, user, "file", resources["generic_file"].id, "transfer_ownership")
    assert await permissions.can_perform_action(
        db_session,
        user,
        "file",
        resources["generic_file"].id,
        "permanent_delete",
    ) is (role_slug == "system_administrator")


@pytest.mark.asyncio
async def test_legacy_admin_always_adds_system_administrator_without_legacy_editor_viewer_overlay(db_session):
    resources = await _document_fixture(db_session)
    legacy_admin = await _user(db_session, "legacy-admin@test.com", role="admin")
    await _assign_role(db_session, legacy_admin, "assistant_master")
    legacy_editor = await _user(db_session, "legacy-editor@test.com", role="editor")
    await _assign_role(db_session, legacy_editor, "assistant_master")

    assert "system_administrator" in await rbac.effective_role_slugs(db_session, legacy_admin)
    assert "data_capture_officer" not in await rbac.effective_role_slugs(db_session, legacy_editor)
    assert await permissions.can_perform_action(
        db_session, legacy_admin, "file", resources["generic_file"].id, "permanent_delete"
    )


@pytest.mark.asyncio
async def test_assistant_station_scope_is_normalized_multi_station_and_never_leaks_to_siblings(db_session):
    resources = await _document_fixture(db_session)
    assistant = await _user(db_session, "assistant@test.com")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, [" Mbabane ", "PIGG'S_PEAK"])

    assert await permissions.can_perform_action(db_session, assistant, "file", resources["mbabane_file"].id, "move")
    assert not await permissions.can_perform_action(db_session, assistant, "file", resources["siteki_file"].id, "view")
    assert await permissions.automatic_scope(db_session, assistant, "folder", resources["mbabane_root"].id) == "station"
    assert await permissions.automatic_scope(db_session, assistant, "folder", resources["estate_container"].id) == "traversal"
    assert await permissions.can_perform_action(db_session, assistant, "folder", resources["estate_container"].id, "traverse")
    assert not await permissions.can_perform_action(db_session, assistant, "folder", resources["estate_container"].id, "rename")
    assert await permissions.automatic_scope(db_session, assistant, "workspace", resources["workspace"].id) == "traversal"


@pytest.mark.asyncio
async def test_nearest_estate_root_controls_nested_station_scope(db_session):
    resources = await _document_fixture(db_session)
    assistant = await _user(db_session, "nested-estate-assistant@test.com")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])

    resources["siteki_root"].parent_id = resources["mbabane_root"].id
    await db_session.flush()

    assert await permissions.automatic_scope(
        db_session, assistant, "folder", resources["siteki_root"].id
    ) is None
    assert not await permissions.can_perform_action(
        db_session, assistant, "file", resources["siteki_file"].id, "view"
    )


@pytest.mark.asyncio
async def test_viewer_file_filter_batches_authorization_queries(db_session):
    resources = await _document_fixture(db_session)
    assistant = await _user(db_session, "batch-filter-assistant@test.com")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])
    await db_session.commit()

    query_count = 0

    def count_query(*_args):
        nonlocal query_count
        query_count += 1

    engine = db_session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", count_query)
    try:
        candidates = [resources["mbabane_file"], resources["siteki_file"]] * 100
        accessible = await permissions.filter_accessible_files(
            db_session, assistant, candidates
        )
    finally:
        event.remove(engine, "before_cursor_execute", count_query)

    assert accessible == [resources["mbabane_file"]] * 100
    assert query_count < 30


@pytest.mark.asyncio
async def test_batched_viewer_filter_preserves_deleted_resource_policy(db_session):
    resources = await _document_fixture(db_session)
    global_user = await _user(db_session, "deleted-filter-global@test.com")
    await _assign_role(db_session, global_user, "master")
    resources["mbabane_file"].is_deleted = True
    resources["mbabane_file"].deleted_at = datetime.utcnow()
    await db_session.flush()

    candidates = [resources["mbabane_file"], resources["siteki_file"]]
    assert await permissions.filter_accessible_files(
        db_session, global_user, candidates
    ) == [resources["siteki_file"]]
    assert await permissions.filter_accessible_files(
        db_session, global_user, candidates, include_deleted=True
    ) == candidates

    ordinary_user = await _user(db_session, "deleted-filter-ordinary@test.com")
    resources["mbabane_file"].is_deleted = False
    resources["mbabane_file"].deleted_at = None
    resources["mbabane_nested"].is_deleted = True
    resources["mbabane_nested"].deleted_at = datetime.utcnow()
    db_session.add(
        models.WorkspaceMember(
            workspace_id=resources["workspace"].id,
            user_id=ordinary_user.id,
            permission_level="viewer",
            created_by_id=resources["owner"].id,
        )
    )
    await db_session.flush()

    expected = [
        file_record
        for file_record in candidates
        if await permissions.can_perform_action(
            db_session, ordinary_user, "file", file_record.id, "view"
        )
    ]
    assert expected == [resources["siteki_file"]]
    assert await permissions.filter_accessible_files(
        db_session, ordinary_user, candidates
    ) == expected

    workspace_owner = await _user(db_session, "deleted-filter-workspace-owner@test.com")
    resources["workspace"].owner_id = workspace_owner.id
    await db_session.flush()
    assert not await permissions.can_perform_action(
        db_session,
        workspace_owner,
        "file",
        resources["mbabane_file"].id,
        "view",
    )
    assert await permissions.filter_accessible_files(
        db_session,
        workspace_owner,
        [resources["mbabane_file"]],
    ) == []


@pytest.mark.asyncio
async def test_folder_trash_uses_role_and_station_restore_scope(client: AsyncClient, db_session):
    resources = await _document_fixture(db_session)
    master_headers, master_id = await _register_and_login(client, "folder-trash-master@test.com")
    assistant_headers, assistant_id = await _register_and_login(
        client, "folder-trash-assistant@test.com"
    )
    master = (
        await db_session.execute(select(models.User).where(models.User.id == master_id))
    ).scalar_one()
    assistant = (
        await db_session.execute(select(models.User).where(models.User.id == assistant_id))
    ).scalar_one()
    await _assign_role(db_session, master, "master")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])

    mbabane_trash = models.Folder(
        name="Mbabane trash",
        parent_id=resources["mbabane_root"].id,
        workspace_id=resources["workspace"].id,
        created_by_id=resources["owner"].id,
        is_deleted=True,
        deleted_at=datetime.utcnow(),
    )
    siteki_trash = models.Folder(
        name="Siteki trash",
        parent_id=resources["siteki_root"].id,
        workspace_id=resources["workspace"].id,
        created_by_id=resources["owner"].id,
        is_deleted=True,
        deleted_at=datetime.utcnow(),
    )
    db_session.add_all([mbabane_trash, siteki_trash])
    await db_session.commit()

    master_response = await client.get("/api/v1/folders/trash", headers=master_headers)
    assistant_response = await client.get("/api/v1/folders/trash", headers=assistant_headers)

    assert master_response.status_code == 200
    assert {item["id"] for item in master_response.json()} >= {
        str(mbabane_trash.id),
        str(siteki_trash.id),
    }
    assert assistant_response.status_code == 200
    assert {item["id"] for item in assistant_response.json()} == {str(mbabane_trash.id)}


@pytest.mark.asyncio
async def test_file_in_estate_container_does_not_inherit_folder_traversal_scope(db_session):
    resources = await _document_fixture(db_session)
    assistant = await _user(db_session, "container-file-assistant@test.com")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])

    assert await permissions.automatic_scope(
        db_session, assistant, "file", resources["estate_container_file"].id
    ) is None
    assert not await permissions.can_perform_action(
        db_session, assistant, "file", resources["estate_container_file"].id, "traverse"
    )


@pytest.mark.asyncio
async def test_piggs_peak_and_invalid_or_blank_estate_stations_are_resolved_from_exact_metadata_path(db_session):
    resources = await _document_fixture(db_session)
    piggs_root = models.Folder(
        name="Pigg's Peak estate",
        parent_id=resources["estate_container"].id,
        workspace_id=resources["workspace"].id,
        created_by_id=resources["owner"].id,
    )
    blank_root = models.Folder(
        name="Blank station estate",
        parent_id=resources["estate_container"].id,
        workspace_id=resources["workspace"].id,
        created_by_id=resources["owner"].id,
    )
    invalid_root = models.Folder(
        name="Invalid station estate",
        parent_id=resources["estate_container"].id,
        workspace_id=resources["workspace"].id,
        created_by_id=resources["owner"].id,
    )
    db_session.add_all([piggs_root, blank_root, invalid_root])
    await db_session.flush()
    for root, station in ((piggs_root, " Pigg’s Peak "), (blank_root, ""), (invalid_root, "Unknown Office")):
        db_session.add(
            models.EstateFile(
                workspace_id=resources["workspace"].id,
                folder_id=root.id,
                estate_file_no=f"POLICY/{root.name}",
                deceased_first_names="Test",
                deceased_surname="Estate",
                deceased_full_name="Test Estate",
                masters_number=None,
                folder_name=root.name,
                metadata_payload={"file_identification": {"region_office": station}},
                scan_folders={},
                created_by_id=resources["owner"].id,
            )
        )
    await db_session.flush()
    assistant = await _user(db_session, "piggs-assistant@test.com")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["piggs_peak"])

    assert await permissions.can_perform_action(db_session, assistant, "folder", piggs_root.id, "view")
    assert not await permissions.can_perform_action(db_session, assistant, "folder", blank_root.id, "view")
    assert not await permissions.can_perform_action(db_session, assistant, "folder", invalid_root.id, "view")


@pytest.mark.asyncio
async def test_station_policy_is_cycle_safe_and_explicit_permission_remains_most_permissive(db_session):
    resources = await _document_fixture(db_session)
    assistant = await _user(db_session, "shared-assistant@test.com")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])
    cycle = models.Folder(
        name="cycle", parent_id=None, workspace_id=resources["workspace"].id, created_by_id=resources["owner"].id
    )
    db_session.add(cycle)
    await db_session.flush()
    cycle.parent_id = cycle.id
    db_session.add(
        models.ResourcePermission(
            subject_type="user",
            subject_id=assistant.id,
            resource_type="file",
            resource_id=resources["siteki_file"].id,
            permission_level="manager",
            granted_by_id=resources["owner"].id,
        )
    )
    await db_session.flush()

    assert await permissions.automatic_scope(db_session, assistant, "folder", cycle.id) is None
    assert await permissions.can_perform_action(db_session, assistant, "file", resources["siteki_file"].id, "share")


@pytest.mark.asyncio
async def test_permanent_delete_and_explicit_only_actions_ignore_automatic_role_scope(db_session):
    resources = await _document_fixture(db_session)
    master = await _user(db_session, "master-owner@test.com")
    await _assign_role(db_session, master, "master")
    db_session.add_all(
        [
            models.ResourcePermission(
                subject_type="user",
                subject_id=master.id,
                resource_type="file",
                resource_id=resources["generic_file"].id,
                permission_level="owner",
                granted_by_id=resources["owner"].id,
            ),
            models.ResourcePermission(
                subject_type="user",
                subject_id=master.id,
                resource_type="folder",
                resource_id=resources["generic_folder"].id,
                permission_level="contributor",
                granted_by_id=resources["owner"].id,
            ),
            models.ResourcePermission(
                subject_type="user",
                subject_id=master.id,
                resource_type="file",
                resource_id=resources["generic_file"].id,
                permission_level="manager",
                granted_by_id=resources["owner"].id,
            ),
        ]
    )
    await db_session.flush()

    assert not await permissions.can_perform_action(
        db_session, master, "file", resources["generic_file"].id, "permanent_delete"
    )
    assert await permissions.can_perform_action(
        db_session, master, "folder", resources["generic_folder"].id, "upload_new"
    )
    assert await permissions.can_perform_action(
        db_session, master, "file", resources["generic_file"].id, "transfer_ownership"
    )


@pytest.mark.asyncio
async def test_require_action_uses_not_found_for_non_viewable_and_forbidden_for_visible_denial(db_session):
    resources = await _document_fixture(db_session)
    assistant = await _user(db_session, "require-action@test.com")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])

    with pytest.raises(HTTPException) as hidden:
        await permissions.require_action(db_session, assistant, "file", resources["siteki_file"].id, "share")
    assert hidden.value.status_code == 404

    db_session.add(
        models.ResourcePermission(
            subject_type="user",
            subject_id=assistant.id,
            resource_type="file",
            resource_id=resources["siteki_file"].id,
            permission_level="viewer",
            granted_by_id=resources["owner"].id,
        )
    )
    await db_session.flush()
    with pytest.raises(HTTPException) as denied:
        await permissions.require_action(db_session, assistant, "file", resources["siteki_file"].id, "share")
    assert denied.value.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["view", "share"])
async def test_require_action_hides_traversal_only_folder_for_non_traverse_actions(db_session, action):
    resources = await _document_fixture(db_session)
    assistant = await _user(db_session, f"traversal-only-{action}@test.com")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])

    assert await permissions.automatic_scope(
        db_session, assistant, "folder", resources["estate_container"].id
    ) == "traversal"
    with pytest.raises(HTTPException) as denied:
        await permissions.require_action(
            db_session, assistant, "folder", resources["estate_container"].id, action
        )
    assert denied.value.status_code == 404


async def _role_action_api_fixture(
    client: AsyncClient,
    db_session,
    monkeypatch,
    role_slug: str,
) -> dict:
    resources = await _document_fixture(db_session)
    actor_headers, actor_id = await _register_and_login(
        client, f"role-action-matrix-{role_slug}@test.com"
    )
    _recipient_headers, recipient_id = await _register_and_login(
        client, f"role-action-matrix-recipient-{role_slug}@test.com"
    )
    actor = (
        await db_session.execute(select(models.User).where(models.User.id == actor_id))
    ).scalar_one()
    await _assign_role(db_session, actor, role_slug)
    if role_slug == "assistant_master":
        await stations.replace_station_assignments(db_session, actor.id, ["mbabane"])
        file_record = resources["mbabane_file"]
        managed_folder = resources["mbabane_nested"]
        destination = resources["mbabane_nested"]
        folder_destination = resources["mbabane_root"]
    else:
        file_record = resources["generic_file"]
        managed_folder = resources["generic_folder"]
        destination = resources["siteki_root"]
        folder_destination = resources["estate_container"]

    file_record.mime_type = "image/png"
    file_record.barcode_value = f"ROLE-{role_slug}"
    file_record.barcode_format = "code128"
    file_record.barcode_detected_at = datetime.utcnow()
    version = models.FileVersion(
        file_id=file_record.id,
        version_number=1,
        storage_key=f"{file_record.id}/1",
        size_bytes=16,
        hash_sha256=uuid.uuid4().hex,
        created_by_id=resources["owner"].id,
        change_note=None,
        virus_scan_status="clean",
    )
    db_session.add(version)
    await db_session.flush()
    file_record.current_version_id = version.id
    await db_session.commit()
    storage = _RoleActionStorage()
    storage.objects[version.storage_key] = b"role-action-file"
    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: storage)
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")
    monkeypatch.setattr("app.api.v1.files.queue_virus_scan", lambda _version_id: None)
    monkeypatch.setattr("app.api.v1.files.task_index_file", None)
    monkeypatch.setattr("app.api.v1.files.log_audit", None)
    return {
        "headers": actor_headers,
        "recipient_id": recipient_id,
        "file": file_record,
        "managed_folder": managed_folder,
        "destination": destination,
        "folder_destination": folder_destination,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_slug", ["system_administrator", "master", "deputy_master", "assistant_master"]
)
async def test_role_action_read_and_stream_api_matrix(
    client: AsyncClient,
    db_session,
    monkeypatch,
    role_slug,
):
    fixture = await _role_action_api_fixture(client, db_session, monkeypatch, role_slug)
    actor_headers = fixture["headers"]
    file_id = str(fixture["file"].id)

    assert (await client.get(f"/api/v1/files/{file_id}/info", headers=actor_headers)).status_code == 200
    assert (await client.get(f"/api/v1/files/{file_id}/barcode", headers=actor_headers)).status_code == 200
    assert (await client.get(f"/api/v1/files/{file_id}/versions", headers=actor_headers)).status_code == 200
    assert (await client.post(f"/api/v1/files/{file_id}/star", headers=actor_headers)).status_code == 201
    assert (await client.delete(f"/api/v1/files/{file_id}/star", headers=actor_headers)).status_code == 204
    assert (await client.get(f"/api/v1/files/{file_id}", headers=actor_headers)).status_code == 200
    assert (await client.get(f"/api/v1/files/{file_id}/preview", headers=actor_headers)).status_code == 200
    assert (
        await client.get(f"/api/v1/files/{file_id}/preview/content", headers=actor_headers)
    ).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_slug", ["system_administrator", "master", "deputy_master", "assistant_master"]
)
async def test_role_action_version_upload_api_matrix(
    client: AsyncClient,
    db_session,
    monkeypatch,
    role_slug,
):
    fixture = await _role_action_api_fixture(client, db_session, monkeypatch, role_slug)
    actor_headers = fixture["headers"]
    file_id = str(fixture["file"].id)

    assert (
        await client.post(
            f"/api/v1/files/{file_id}/versions",
            files={"file": ("version-2.png", io.BytesIO(b"role-action-version"), "image/png")},
            data={"change_note": "role action"},
            headers=actor_headers,
        )
    ).status_code == 201


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role_slug", ["system_administrator", "master", "deputy_master", "assistant_master"]
)
async def test_role_action_management_api_matrix(
    client: AsyncClient,
    db_session,
    monkeypatch,
    role_slug,
):
    fixture = await _role_action_api_fixture(client, db_session, monkeypatch, role_slug)
    actor_headers = fixture["headers"]
    recipient_id = fixture["recipient_id"]
    file_id = str(fixture["file"].id)
    destination = fixture["destination"]
    managed_folder = fixture["managed_folder"]
    folder_destination = fixture["folder_destination"]

    assert (
        await client.patch(
            f"/api/v1/files/{file_id}",
            json={"name": f"renamed-{role_slug}.png"},
            headers=actor_headers,
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/files/{file_id}/move",
            json={"folder_id": str(destination.id)},
            headers=actor_headers,
        )
    ).status_code == 200
    grant = await client.post(
        "/api/v1/permissions",
        json={
            "subject_type": "user",
            "subject_id": str(recipient_id),
            "resource_type": "file",
            "resource_id": file_id,
            "permission_level": "viewer",
        },
        headers=actor_headers,
    )
    assert grant.status_code == 201, grant.text
    listed = await client.get(f"/api/v1/permissions/file/{file_id}", headers=actor_headers)
    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()} == {grant.json()["id"]}
    assert (
        await client.delete(f"/api/v1/permissions/{grant.json()['id']}", headers=actor_headers)
    ).status_code == 204
    assert (await client.delete(f"/api/v1/files/{file_id}", headers=actor_headers)).status_code == 200
    assert (await client.post(f"/api/v1/files/{file_id}/restore", headers=actor_headers)).status_code == 200

    folder_id = str(managed_folder.id)
    assert (
        await client.patch(
            f"/api/v1/folders/{folder_id}",
            json={"name": f"Managed {role_slug}"},
            headers=actor_headers,
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/folders/{folder_id}/move",
            json={"new_parent_id": str(folder_destination.id)},
            headers=actor_headers,
        )
    ).status_code == 200
    assert (await client.delete(f"/api/v1/folders/{folder_id}", headers=actor_headers)).status_code == 200
    assert (
        await client.post(f"/api/v1/folders/{folder_id}/restore", headers=actor_headers)
    ).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("role_slug", ["master", "assistant_master"])
async def test_automatic_share_cannot_create_grants_for_excluded_actions(
    client: AsyncClient,
    db_session,
    role_slug,
):
    resources = await _document_fixture(db_session)
    actor_headers, actor_id = await _register_and_login(
        client, f"automatic-share-{role_slug}@test.com"
    )
    actor = (
        await db_session.execute(select(models.User).where(models.User.id == actor_id))
    ).scalar_one()
    await _assign_role(db_session, actor, role_slug)
    if role_slug == "assistant_master":
        await stations.replace_station_assignments(db_session, actor.id, ["mbabane"])
        file_record = resources["mbabane_file"]
    else:
        file_record = resources["generic_file"]
    await db_session.commit()

    direct_grant = await client.post(
        "/api/v1/permissions",
        json={
            "subject_type": "user",
            "subject_id": str(actor.id),
            "resource_type": "file",
            "resource_id": str(file_record.id),
            "permission_level": "contributor",
        },
        headers=actor_headers,
    )
    group = await client.post(
        "/api/v1/permissions/groups",
        json={"name": f"Automatic share {role_slug}"},
        headers=actor_headers,
    )
    group_grant = await client.post(
        "/api/v1/permissions",
        json={
            "subject_type": "group",
            "subject_id": group.json()["id"],
            "resource_type": "file",
            "resource_id": str(file_record.id),
            "permission_level": "manager",
        },
        headers=actor_headers,
    )

    assert direct_grant.status_code == 403
    assert group_grant.status_code == 403
    grants = (
        await db_session.execute(
            select(models.ResourcePermission).where(
                models.ResourcePermission.resource_id == file_record.id
            )
        )
    ).scalars().all()
    assert grants == []


@pytest.mark.asyncio
async def test_station_role_cannot_move_managed_folder_to_traversal_only_workspace_root(
    client: AsyncClient,
    db_session,
):
    resources = await _document_fixture(db_session)
    assistant_headers, assistant_id = await _register_and_login(
        client, "move-to-root-assistant@test.com"
    )
    assistant = (
        await db_session.execute(select(models.User).where(models.User.id == assistant_id))
    ).scalar_one()
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])
    await db_session.commit()

    response = await client.post(
        f"/api/v1/folders/{resources['mbabane_nested'].id}/move",
        json={"new_parent_id": None},
        headers=assistant_headers,
    )

    assert response.status_code in {403, 404}
    await db_session.refresh(resources["mbabane_nested"])
    assert resources["mbabane_nested"].parent_id == resources["mbabane_root"].id


@pytest.mark.asyncio
async def test_station_role_cannot_restore_traversal_only_deleted_ancestor(
    client: AsyncClient,
    db_session,
):
    resources = await _document_fixture(db_session)
    assistant_headers, assistant_id = await _register_and_login(
        client, "restore-ancestor-assistant@test.com"
    )
    assistant = (
        await db_session.execute(select(models.User).where(models.User.id == assistant_id))
    ).scalar_one()
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])
    resources["mbabane_nested"].is_deleted = True
    resources["mbabane_nested"].deleted_at = datetime.utcnow()
    resources["estate_container"].is_deleted = True
    resources["estate_container"].deleted_at = datetime.utcnow()
    await db_session.commit()

    response = await client.post(
        f"/api/v1/folders/{resources['mbabane_nested'].id}/restore",
        headers=assistant_headers,
    )

    assert response.status_code in {403, 404}
    await db_session.refresh(resources["mbabane_nested"])
    await db_session.refresh(resources["estate_container"])
    assert resources["mbabane_nested"].is_deleted is True
    assert resources["estate_container"].is_deleted is True


@pytest.mark.asyncio
async def test_permanent_delete_boundary_and_audit_survive_file_and_folder_deletion(
    client: AsyncClient,
    db_session,
):
    resources = await _document_fixture(db_session)
    master_headers, master_id = await _register_and_login(client, "permanent-master@test.com")
    sysadmin_headers, sysadmin_id = await _register_and_login(
        client, "permanent-system-administrator@test.com"
    )
    _target_headers, target_id = await _register_and_login(client, "permanent-target@test.com")
    assistant_headers, assistant_id = await _register_and_login(
        client, "permanent-assistant@test.com"
    )
    master = (
        await db_session.execute(select(models.User).where(models.User.id == master_id))
    ).scalar_one()
    sysadmin = (
        await db_session.execute(select(models.User).where(models.User.id == sysadmin_id))
    ).scalar_one()
    assistant = (
        await db_session.execute(select(models.User).where(models.User.id == assistant_id))
    ).scalar_one()
    await _assign_role(db_session, master, "master")
    await _assign_role(db_session, sysadmin, "system_administrator")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])
    nested_folder = models.Folder(
        name="Nested permanent delete",
        parent_id=resources["generic_folder"].id,
        workspace_id=resources["workspace"].id,
        created_by_id=resources["owner"].id,
    )
    db_session.add(nested_folder)
    await db_session.flush()
    nested_file = models.FileRecord(
        name="nested-permanent.txt",
        mime_type="text/plain",
        size_bytes=1,
        hash_sha256=uuid.uuid4().hex,
        folder_id=nested_folder.id,
        uploaded_by=resources["owner"].id,
    )
    db_session.add(nested_file)
    await db_session.flush()
    resources["generic_file"].is_deleted = True
    resources["generic_file"].deleted_at = datetime.utcnow()
    resources["generic_folder"].is_deleted = True
    resources["generic_folder"].deleted_at = datetime.utcnow()
    await db_session.commit()

    assert (
        await client.delete(
            f"/api/v1/files/{resources['generic_file'].id}/permanent", headers=master_headers
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/folders/{resources['generic_folder'].id}/permanent",
            headers=master_headers,
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/files/{resources['mbabane_file'].id}/transfer-ownership",
            json={"new_owner_id": str(target_id)},
            headers=master_headers,
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/files/upload",
            files={"file": ("forbidden.txt", io.BytesIO(b"forbidden"), "text/plain")},
            data={"folder_id": str(resources["mbabane_root"].id)},
            headers=assistant_headers,
        )
    ).status_code in {403, 404}

    file_id = resources["generic_file"].id
    file_name = resources["generic_file"].name
    file_owner_id = resources["generic_file"].uploaded_by
    folder_id = resources["generic_folder"].id
    folder_name = resources["generic_folder"].name
    folder_creator_id = resources["generic_folder"].created_by_id
    assert (
        await client.delete(f"/api/v1/files/{file_id}/permanent", headers=sysadmin_headers)
    ).status_code == 204
    assert (
        await client.delete(f"/api/v1/folders/{folder_id}/permanent", headers=sysadmin_headers)
    ).status_code == 204

    entries = (
        await db_session.execute(
            select(models.AuditEntry).where(
                models.AuditEntry.action.in_(
                    ("file.permanently_deleted", "folder.permanently_deleted")
                )
            )
        )
    ).scalars().all()
    entries_by_resource = {(entry.action, entry.resource_id): entry for entry in entries}
    file_entry = entries_by_resource[("file.permanently_deleted", file_id)]
    assert file_entry.user_id == sysadmin.id
    assert file_entry.resource_id == file_id
    assert file_entry.metadata_ == {
        "name": file_name,
        "owner_id": str(file_owner_id),
        "authorization_source": "global_role",
    }
    folder_entry = entries_by_resource[("folder.permanently_deleted", folder_id)]
    assert folder_entry.user_id == sysadmin.id
    assert folder_entry.resource_id == folder_id
    assert folder_entry.metadata_ == {
        "name": folder_name,
        "creator_id": str(folder_creator_id),
        "authorization_source": "global_role",
    }
    nested_folder_entry = entries_by_resource[
        ("folder.permanently_deleted", nested_folder.id)
    ]
    assert nested_folder_entry.metadata_ == {
        "name": nested_folder.name,
        "creator_id": str(nested_folder.created_by_id),
        "authorization_source": "global_role",
    }
    nested_file_entry = entries_by_resource[("file.permanently_deleted", nested_file.id)]
    assert nested_file_entry.metadata_ == {
        "name": nested_file.name,
        "owner_id": str(nested_file.uploaded_by),
        "authorization_source": "global_role",
    }


@pytest.mark.asyncio
async def test_document_discovery_and_navigation_follow_global_and_station_scope(
    client: AsyncClient,
    db_session,
):
    owner_headers, owner_id = await _register_and_login(client, "discovery-owner@test.com")
    global_users: dict[str, tuple[dict, models.User]] = {}
    for role_slug in ("system_administrator", "master", "deputy_master"):
        headers, user_id = await _register_and_login(client, f"discovery-{role_slug}@test.com")
        user = (
            await db_session.execute(select(models.User).where(models.User.id == user_id))
        ).scalar_one()
        await _assign_role(db_session, user, role_slug)
        global_users[role_slug] = (headers, user)

    mbabane_headers, mbabane_id = await _register_and_login(client, "discovery-mbabane@test.com")
    mbabane_assistant = (
        await db_session.execute(select(models.User).where(models.User.id == mbabane_id))
    ).scalar_one()
    await _assign_role(db_session, mbabane_assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, mbabane_id, ["mbabane"])

    siteki_headers, siteki_id = await _register_and_login(client, "discovery-siteki@test.com")
    siteki_assistant = (
        await db_session.execute(select(models.User).where(models.User.id == siteki_id))
    ).scalar_one()
    await _assign_role(db_session, siteki_assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, siteki_id, ["siteki"])

    unrelated_headers, unrelated_id = await _register_and_login(client, "discovery-unrelated@test.com")
    owner = (
        await db_session.execute(select(models.User).where(models.User.id == owner_id))
    ).scalar_one()
    unrelated = (
        await db_session.execute(select(models.User).where(models.User.id == unrelated_id))
    ).scalar_one()

    workspace = models.Workspace(name="Discovery estate records", type="records", owner_id=owner.id)
    other_workspace = models.Workspace(name="Discovery second workspace", type="team", owner_id=unrelated.id)
    db_session.add_all([workspace, other_workspace])
    await db_session.flush()
    estate_container = models.Folder(
        name="Estate Files", workspace_id=workspace.id, parent_id=None, created_by_id=owner.id
    )
    generic_folder = models.Folder(
        name="General Uploads", workspace_id=workspace.id, parent_id=None, created_by_id=owner.id
    )
    db_session.add_all([estate_container, generic_folder])
    await db_session.flush()
    mbabane_root = models.Folder(
        name="Mbabane Estate", workspace_id=workspace.id, parent_id=estate_container.id, created_by_id=owner.id
    )
    siteki_root = models.Folder(
        name="Siteki Estate", workspace_id=workspace.id, parent_id=estate_container.id, created_by_id=owner.id
    )
    db_session.add_all([mbabane_root, siteki_root])
    await db_session.flush()
    mbabane_scans = models.Folder(
        name="Mbabane Scans", workspace_id=workspace.id, parent_id=mbabane_root.id, created_by_id=owner.id
    )
    db_session.add(mbabane_scans)
    await db_session.flush()

    for root, station in ((mbabane_root, "mbabane"), (siteki_root, "siteki")):
        db_session.add(
            models.EstateFile(
                workspace_id=workspace.id,
                folder_id=root.id,
                estate_file_no=f"DISCOVERY/{station}",
                deceased_first_names="Discovery",
                deceased_surname="Estate",
                deceased_full_name="Discovery Estate",
                masters_number=None,
                folder_name=root.name,
                metadata_payload={"file_identification": {"region_office": station}},
                scan_folders={},
                created_by_id=owner.id,
            )
        )

    def file_record(
        name: str,
        folder_id: uuid.UUID,
        barcode: str,
        *,
        deleted: bool = False,
    ) -> models.FileRecord:
        return models.FileRecord(
            name=name,
            mime_type="text/plain",
            size_bytes=1,
            hash_sha256=uuid.uuid4().hex,
            folder_id=folder_id,
            uploaded_by=owner.id,
            barcode_value=barcode,
            barcode_format="code128",
            barcode_detected_at=datetime.utcnow(),
            is_deleted=deleted,
            deleted_at=datetime.utcnow() if deleted else None,
            lifecycle_state="in_trash" if deleted else "active",
        )

    active_files = {
        "mbabane": file_record("discovery-mbabane.txt", mbabane_scans.id, "DISC-MBABANE"),
        "siteki": file_record("discovery-siteki.txt", siteki_root.id, "DISC-SITEKI"),
        "generic": file_record("discovery-generic.txt", generic_folder.id, "DISC-GENERIC"),
        "container": file_record("discovery-container.txt", estate_container.id, "DISC-CONTAINER"),
    }
    deleted_files = {
        "mbabane": file_record(
            "discovery-trash-mbabane.txt", mbabane_scans.id, "TRASH-MBABANE", deleted=True
        ),
        "siteki": file_record(
            "discovery-trash-siteki.txt", siteki_root.id, "TRASH-SITEKI", deleted=True
        ),
        "generic": file_record(
            "discovery-trash-generic.txt", generic_folder.id, "TRASH-GENERIC", deleted=True
        ),
    }
    db_session.add_all([*active_files.values(), *deleted_files.values()])
    await db_session.flush()
    for _role_slug, (_headers, global_user) in global_users.items():
        for file_record_item in active_files.values():
            db_session.add(models.FileStar(user_id=global_user.id, file_id=file_record_item.id))
    for assistant in (mbabane_assistant, siteki_assistant):
        for file_record_item in active_files.values():
            db_session.add(models.FileStar(user_id=assistant.id, file_id=file_record_item.id))
    await db_session.commit()

    assert "assistant_master" in await rbac.effective_role_slugs(db_session, mbabane_assistant)
    assert await stations.assigned_station_ids(db_session, mbabane_assistant.id) == {"mbabane"}
    assert await permissions.automatic_scope(
        db_session, mbabane_assistant, "workspace", workspace.id
    ) == "traversal"

    expected_workspace_ids = {str(workspace.id), str(other_workspace.id)}
    expected_active_ids = {str(file_record_item.id) for file_record_item in active_files.values()}
    expected_deleted_ids = {str(file_record_item.id) for file_record_item in deleted_files.values()}
    navigable_folder_ids = {
        str(estate_container.id),
        str(generic_folder.id),
        str(mbabane_root.id),
        str(siteki_root.id),
        str(mbabane_scans.id),
    }

    for role_slug, (headers, _global_user) in global_users.items():
        workspace_response = await client.get("/api/v1/workspaces", headers=headers)
        assert workspace_response.status_code == 200, (role_slug, workspace_response.text)
        assert expected_workspace_ids <= {item["id"] for item in workspace_response.json()}

        discovered_folder_ids: set[str] = set()
        discovered_file_ids: set[str] = set()
        root = await client.get("/api/v1/folders", params={"workspace_id": str(workspace.id)}, headers=headers)
        assert root.status_code == 200, (role_slug, root.text)
        discovered_folder_ids.update(item["id"] for item in root.json()["items"])
        for folder_id in navigable_folder_ids:
            details = await client.get(f"/api/v1/folders/{folder_id}", headers=headers)
            contents = await client.get(f"/api/v1/folders/{folder_id}/contents", headers=headers)
            assert details.status_code == 200, (role_slug, folder_id, details.text)
            assert contents.status_code == 200, (role_slug, folder_id, contents.text)
            for item in contents.json()["items"]:
                if item["type"] == "folder":
                    discovered_folder_ids.add(item["id"])
                else:
                    discovered_file_ids.add(item["id"])
        assert navigable_folder_ids <= discovered_folder_ids
        assert expected_active_ids <= discovered_file_ids

        for file_record_item in active_files.values():
            info = await client.get(f"/api/v1/files/{file_record_item.id}/info", headers=headers)
            barcode = await client.get(f"/api/v1/files/barcode/{file_record_item.barcode_value}", headers=headers)
            assert info.status_code == 200, (role_slug, file_record_item.name, info.text)
            assert barcode.status_code == 200, (role_slug, file_record_item.name, barcode.text)

        search = await client.get(
            "/api/v1/search", params={"q": "discovery-", "size": 20}, headers=headers
        )
        starred = await client.get("/api/v1/files/starred", headers=headers)
        trash = await client.get("/api/v1/files/trash", headers=headers)
        shared = await client.get("/api/v1/files/shared-with-me", headers=headers)
        assert search.status_code == 200, (role_slug, search.text)
        assert {item["id"] for item in search.json()["items"]} == expected_active_ids
        assert {item["id"] for item in starred.json()} == expected_active_ids
        assert {item["id"] for item in trash.json()} == expected_deleted_ids
        assert shared.json() == []

    mbabane_workspace_response = await client.get("/api/v1/workspaces", headers=mbabane_headers)
    assert str(workspace.id) in {item["id"] for item in mbabane_workspace_response.json()}
    assert str(other_workspace.id) not in {item["id"] for item in mbabane_workspace_response.json()}

    mbabane_root_contents = await client.get(
        "/api/v1/folders", params={"workspace_id": str(workspace.id)}, headers=mbabane_headers
    )
    assert {item["id"] for item in mbabane_root_contents.json()["items"]} == {str(estate_container.id)}
    container_details = await client.get(f"/api/v1/folders/{estate_container.id}", headers=mbabane_headers)
    container_contents = await client.get(
        f"/api/v1/folders/{estate_container.id}/contents", headers=mbabane_headers
    )
    container_tree = await client.get(f"/api/v1/folders/{estate_container.id}/tree", headers=mbabane_headers)
    breadcrumb = await client.get(f"/api/v1/folders/{mbabane_scans.id}/breadcrumb", headers=mbabane_headers)
    mbabane_contents = await client.get(f"/api/v1/folders/{mbabane_scans.id}/contents", headers=mbabane_headers)
    assert container_details.status_code == 200, container_details.text
    assert {item["id"] for item in container_contents.json()["items"]} == {str(mbabane_root.id)}
    assert [item["id"] for item in container_tree.json()["children"]] == [str(mbabane_root.id)]
    assert [item["id"] for item in breadcrumb.json()] == [
        str(estate_container.id),
        str(mbabane_root.id),
        str(mbabane_scans.id),
    ]
    assert {item["id"] for item in mbabane_contents.json()["items"]} == {str(active_files["mbabane"].id)}

    for key, file_record_item in active_files.items():
        info = await client.get(f"/api/v1/files/{file_record_item.id}/info", headers=mbabane_headers)
        barcode = await client.get(f"/api/v1/files/barcode/{file_record_item.barcode_value}", headers=mbabane_headers)
        expected_status = 200 if key == "mbabane" else 404
        assert info.status_code == expected_status, (key, info.text)
        assert barcode.status_code == expected_status, (key, barcode.text)
    assistant_search = await client.get(
        "/api/v1/search", params={"q": "discovery-", "size": 20}, headers=mbabane_headers
    )
    assistant_starred = await client.get("/api/v1/files/starred", headers=mbabane_headers)
    assistant_trash = await client.get("/api/v1/files/trash", headers=mbabane_headers)
    assert {item["id"] for item in assistant_search.json()["items"]} == {str(active_files["mbabane"].id)}
    assert {item["id"] for item in assistant_starred.json()} == {str(active_files["mbabane"].id)}
    assert {item["id"] for item in assistant_trash.json()} == {str(deleted_files["mbabane"].id)}

    siteki_contents = await client.get(
        f"/api/v1/folders/{estate_container.id}/contents", headers=siteki_headers
    )
    assert {item["id"] for item in siteki_contents.json()["items"]} == {str(siteki_root.id)}

    unrelated_workspaces = await client.get("/api/v1/workspaces", headers=unrelated_headers)
    unrelated_info = await client.get(
        f"/api/v1/files/{active_files['mbabane'].id}/info", headers=unrelated_headers
    )
    assert str(workspace.id) not in {item["id"] for item in unrelated_workspaces.json()}
    assert unrelated_info.status_code == 404


@pytest.mark.asyncio
async def test_discovery_filter_uses_named_view_for_global_and_station_scopes(db_session):
    resources = await _document_fixture(db_session)
    master = await _user(db_session, "discovery-filter-master@test.com")
    assistant = await _user(db_session, "discovery-filter-assistant@test.com")
    await _assign_role(db_session, master, "master")
    await _assign_role(db_session, assistant, "assistant_master")
    await stations.replace_station_assignments(db_session, assistant.id, ["mbabane"])
    candidates = [
        resources["mbabane_file"],
        resources["siteki_file"],
        resources["generic_file"],
        resources["estate_container_file"],
    ]

    assert await permissions.filter_accessible_files(db_session, master, candidates) == candidates
    assert await permissions.filter_accessible_files(db_session, assistant, candidates) == [
        resources["mbabane_file"]
    ]
