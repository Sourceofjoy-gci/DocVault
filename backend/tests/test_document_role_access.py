"""Action-aware document access policy tests."""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

import app.models as models
from app.services import permissions, rbac, stations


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
