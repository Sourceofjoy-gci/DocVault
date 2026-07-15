"""Reports module tests."""

import io
import uuid
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models import AuditEntry, EstateFile, ResourcePermission, RetentionCategory, SavedSearch, User
from app.services import rbac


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


async def register_user(client: AsyncClient, email: str, db_session, role: str = "editor") -> tuple[dict, str]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0]},
    )
    result = await db_session.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.role = role
    user_id = str(user.id)
    if role == "admin":
        await rbac.assign_role_to_user(
            db_session, target_user_id=user.id, role_slug="master", assigned_by=user.id
        )
    await db_session.commit()
    db_session.expire_all()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


async def seed_report_data(client: AsyncClient, db_session, mock_minio):
    admin_headers, admin = await register_user(client, "reports-admin@test.com", db_session, "admin")
    _, viewer_id = await register_user(client, "reports-viewer@test.com", db_session, "viewer")
    workspace = await client.post(
        "/api/v1/workspaces",
        json={"name": "Reports Workspace", "type": "records"},
        headers=admin_headers,
    )
    folder = await client.post(
        "/api/v1/folders",
        json={"name": "Reports Folder", "workspace_id": workspace.json()["id"]},
        headers=admin_headers,
    )
    content = b"report payload"
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("report.txt", io.BytesIO(content), "text/plain")},
        data={"folder_id": folder.json()["id"]},
        headers=admin_headers,
    )
    assert upload.status_code == 201, upload.text
    file_id = upload.json()["id"]

    db_session.add(
        ResourcePermission(
            subject_type="user",
            subject_id=uuid.UUID(viewer_id),
            resource_type="file",
            resource_id=uuid.UUID(file_id),
            permission_level="viewer",
            granted_by_id=uuid.UUID(admin),
        )
    )
    db_session.add(
        RetentionCategory(
            name="Reports Retention",
            retention_days=30,
            disposal_action="review",
            workspace_id=uuid.UUID(workspace.json()["id"]),
        )
    )
    db_session.add(
        SavedSearch(user_id=uuid.UUID(admin), name="Recent reports", query="report", filters={})
    )
    db_session.add(
        AuditEntry(user_id=uuid.UUID(admin), action="report.seed", resource_type="file", resource_id=uuid.UUID(file_id))
    )
    await db_session.commit()
    return admin_headers, workspace.json()["id"], len(content)


@pytest.mark.asyncio
async def test_reports_reject_non_admin_users(client: AsyncClient, db_session):
    headers, _ = await register_user(client, "reports-editor@test.com", db_session, "editor")

    response = await client.get("/api/v1/reports/usage", headers=headers)

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_reports_return_usage_sharing_audit_retention_search_storage_and_activity(
    client: AsyncClient, db_session, mock_minio
):
    headers, workspace_id, file_size = await seed_report_data(client, db_session, mock_minio)

    usage = await client.get("/api/v1/reports/usage", headers=headers)
    sharing = await client.get("/api/v1/reports/sharing", headers=headers)
    audit = await client.get("/api/v1/reports/audit", headers=headers)
    retention = await client.get("/api/v1/reports/retention", headers=headers)
    search = await client.get("/api/v1/reports/search", headers=headers)
    storage = await client.get("/api/v1/reports/storage", headers=headers)
    activity = await client.get("/api/v1/reports/user-activity", headers=headers)
    export = await client.get("/api/v1/reports/export.csv", params={"report": "usage"}, headers=headers)

    assert usage.status_code == 200, usage.text
    assert usage.json()["file_count"] == 1
    assert usage.json()["storage_bytes"] == file_size
    assert usage.json()["workspace_count"] == 1
    assert sharing.status_code == 200
    assert sharing.json()["shared_file_count"] == 1
    assert audit.status_code == 200
    assert audit.json()["total_events"] >= 1
    assert "report.seed" in audit.json()["events_by_action"]
    assert retention.status_code == 200
    assert retention.json()["retention_category_count"] == 1
    assert search.status_code == 200
    assert search.json()["saved_search_count"] == 1
    assert storage.status_code == 200
    assert any(item["workspace_id"] == workspace_id and item["storage_bytes"] == file_size for item in storage.json()["workspaces"])
    assert activity.status_code == 200
    assert any(item["email"] == "reports-admin@test.com" and item["uploaded_files"] == 1 for item in activity.json()["users"])
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("text/csv")
    assert "metric,value" in export.text


def estate_report_payload(
    workspace_id: str,
    *,
    estate_file_no: str = "E/500/2026",
    masters_number: str | None = "M/500/2026",
    status: str = "verified",
    scan_quality: str = "clear",
    rescan_required: str = "no",
    file_cover_captured: str = "yes",
    document_index_captured: str = "yes",
    beneficiary_register_captured: str = "yes",
):
    return {
        "workspace_id": workspace_id,
        "estate_file_no": estate_file_no,
        "deceased_first_names": "Lindiwe",
        "deceased_surname": "Nkosi",
        "masters_number": masters_number,
        "digitisation_status": status,
        "metadata": {
            "file_identification": {
                "estate_file_no": estate_file_no,
                "estate_of_late": "Lindiwe Nkosi",
                "masters_number": masters_number,
                "region_office": "mbabane",
                "physical_file_location": "Registry Room A",
                "officer_acting_as_master": "Officer Mabuza",
            },
            "beneficiary_register_header": {
                "estate_late": "Lindiwe Nkosi",
                "file_number": estate_file_no,
            },
            "beneficiary_register": [
                {
                    "date": "2026-06-10",
                    "name_of_beneficiary": "Sipho Nkosi",
                    "book_no": "B-12",
                    "folio_no": "F-7",
                    "balance_to_date": "E1000",
                    "remarks": "",
                },
                {
                    "date": "",
                    "name_of_beneficiary": "",
                    "book_no": "",
                    "folio_no": "",
                    "balance_to_date": "",
                    "remarks": "Unclear handwriting",
                },
            ],
            "document_index": [
                {
                    "folio_no": "F-1",
                    "description_of_document": "File cover",
                    "signature_and_date": "Signed 2026-06-10",
                    "linked_scanned_document": "cover.pdf",
                    "document_category": "file_cover",
                    "remarks": "",
                },
                {
                    "folio_no": "F-2",
                    "description_of_document": "Will",
                    "signature_and_date": "",
                    "linked_scanned_document": "",
                    "document_category": "will",
                    "remarks": "Scan missing",
                },
            ],
            "scanned_attachments": [
                {
                    "scan_type": "file_cover",
                    "file_name": "cover.pdf",
                    "file_size": 1200,
                    "original_page_number": "1",
                    "folio_no": "F-1",
                    "document_description": "File cover",
                    "scan_date": "2026-06-10",
                    "scan_quality": scan_quality,
                    "remarks": "",
                },
                {
                    "scan_type": "document",
                    "file_name": "will.pdf",
                    "file_size": 2200,
                    "original_page_number": "2",
                    "folio_no": "",
                    "document_description": "Will",
                    "scan_date": "2026-06-10",
                    "scan_quality": "poor",
                    "remarks": "Unreadable page",
                },
            ],
            "quality_check": {
                "digitised_by": "Capture Officer",
                "digitisation_date": "2026-06-10",
                "verified_by": "Verifier",
                "verification_date": "2026-06-11" if status == "verified" else "",
                "physical_file_seen": "yes",
                "file_cover_captured": file_cover_captured,
                "beneficiary_register_captured": beneficiary_register_captured,
                "document_index_captured": document_index_captured,
                "all_available_documents_scanned": "yes",
                "rescan_required": rescan_required,
                "data_capture_status": status,
                "quality_control_remarks": "Ready for verification",
            },
        },
    }


async def create_estate_report_record(
    client: AsyncClient,
    *,
    capture_headers: dict,
    reviewer_headers: dict,
    db_session,
    reviewer_id: str,
    payload: dict,
) -> dict:
    """Seed report fixtures through the same estate workflow users exercise."""
    target_status = payload["digitisation_status"]
    create_payload = {**payload, "digitisation_status": "draft"}

    created = await client.post(
        "/api/v1/estate-files",
        json=create_payload,
        headers=capture_headers,
    )
    assert created.status_code == 201, created.text
    estate_file_id = created.json()["id"]
    estate_result = await db_session.execute(
        select(EstateFile).where(EstateFile.id == uuid.UUID(estate_file_id))
    )
    estate_result.scalar_one().assigned_to_id = uuid.UUID(reviewer_id)
    await db_session.commit()

    if target_status in {"submitted_quality_check", "reviewed", "verified", "needs_correction"}:
        submitted = await client.post(
            f"/api/v1/estate-files/{estate_file_id}/submit-quality-check",
            json={"remarks": "Submitted for report fixture"},
            headers=capture_headers,
        )
        assert submitted.status_code == 200, submitted.text

    if target_status == "reviewed":
        reviewed = await client.post(
            f"/api/v1/estate-files/{estate_file_id}/review",
            json={"remarks": "Reviewed for report fixture"},
            headers=reviewer_headers,
        )
        assert reviewed.status_code == 200, reviewed.text
        return reviewed.json()

    if target_status == "verified":
        verified = await client.post(
            f"/api/v1/estate-files/{estate_file_id}/verify",
            json={"remarks": "Verified for report fixture"},
            headers=reviewer_headers,
        )
        assert verified.status_code == 200, verified.text
        return verified.json()

    if target_status == "needs_correction":
        returned = await client.post(
            f"/api/v1/estate-files/{estate_file_id}/return-correction",
            json={"reason": "Correction required for report fixture"},
            headers=reviewer_headers,
        )
        assert returned.status_code == 200, returned.text
        return returned.json()

    if target_status == "submitted_quality_check":
        return submitted.json()

    return created.json()


async def seed_estate_report_records(client: AsyncClient, db_session, mock_minio):
    admin_headers, admin_id = await register_user(client, "estate-reports-admin@test.com", db_session, "admin")
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=uuid.UUID(admin_id),
        role_slug="assistant_master",
        assigned_by=uuid.UUID(admin_id),
    )
    await rbac.assign_role_to_user(
        db_session,
        target_user_id=uuid.UUID(admin_id),
        role_slug="master",
        assigned_by=uuid.UUID(admin_id),
    )
    await db_session.commit()
    capture_headers, _ = await register_user(client, "estate-reports-capture@test.com", db_session, "editor")
    workspace = await client.post(
        "/api/v1/workspaces",
        json={"name": "Estate Reports Workspace", "type": "records"},
        headers=capture_headers,
    )
    workspace_id = workspace.json()["id"]

    primary_data = await create_estate_report_record(
        client,
        capture_headers=capture_headers,
        reviewer_headers=admin_headers,
        db_session=db_session,
        reviewer_id=admin_id,
        payload=estate_report_payload(workspace_id),
    )
    cover_folder_id = primary_data["scan_folders"]["file_cover"]["id"]
    other_folder_id = primary_data["scan_folders"]["other_documents"]["id"]

    for folder_id, file_name in ((cover_folder_id, "cover.pdf"), (other_folder_id, "will.pdf")):
        upload = await client.post(
            "/api/v1/files/upload",
            files={"file": (file_name, io.BytesIO(b"scan payload"), "application/pdf")},
            data={"folder_id": folder_id},
            headers=capture_headers,
        )
        assert upload.status_code == 201, upload.text

    duplicate_data = await create_estate_report_record(
        client,
        capture_headers=capture_headers,
        reviewer_headers=admin_headers,
        db_session=db_session,
        reviewer_id=admin_id,
        payload=estate_report_payload(
            workspace_id,
            estate_file_no="E/500/2026",
            masters_number=None,
            status="needs_correction",
            scan_quality="poor",
            rescan_required="yes",
            file_cover_captured="no",
            document_index_captured="no",
        ),
    )
    return admin_headers, primary_data["id"], duplicate_data["id"]


@pytest.mark.asyncio
async def test_estate_digitisation_dashboard_file_status_and_export(client: AsyncClient, db_session, mock_minio):
    headers, estate_file_id, _ = await seed_estate_report_records(client, db_session, mock_minio)

    dashboard = await client.get("/api/v1/reports/estate/dashboard", headers=headers)
    status = await client.get("/api/v1/reports/estate/file-status", headers=headers)
    summary = await client.get(f"/api/v1/reports/estate/files/{estate_file_id}/digitisation-summary", headers=headers)
    export = await client.get(
        "/api/v1/reports/estate/export.csv",
        params={"report": "file-status"},
        headers=headers,
    )

    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["cards"]["total_files_registered"] == 2
    assert dashboard.json()["cards"]["files_verified"] == 1
    assert dashboard.json()["cards"]["files_requiring_correction"] == 1
    assert dashboard.json()["cards"]["files_with_duplicate_file_number_warnings"] == 2
    assert len(dashboard.json()["status_distribution"]) >= 2
    assert "average_files_captured_per_day" in dashboard.json()["supervisor_metrics"]

    assert status.status_code == 200, status.text
    rows = status.json()["items"]
    assert status.json()["total"] == 2
    assert rows[0]["estate_file_no"] == "E/500/2026"
    assert {"estate_file_no", "masters_number", "capture_status", "verification_status", "action_required"} <= set(rows[0])
    assert any(row["duplicate_file_warning"] for row in rows)

    assert summary.status_code == 200, summary.text
    assert summary.json()["file"]["id"] == estate_file_id
    assert "capture_completeness" in summary.json()["sections"]
    assert "activity_timeline" in summary.json()

    assert export.status_code == 200, export.text
    assert export.headers["content-type"].startswith("text/csv")
    assert "Estate File No." in export.text
    assert "E/500/2026" in export.text


@pytest.mark.asyncio
async def test_estate_digitisation_detail_reports_and_exceptions(client: AsyncClient, db_session, mock_minio):
    headers, _, _ = await seed_estate_report_records(client, db_session, mock_minio)

    scanned = await client.get("/api/v1/reports/estate/scanned-documents", headers=headers)
    document_index = await client.get("/api/v1/reports/estate/document-index", headers=headers)
    beneficiaries = await client.get("/api/v1/reports/estate/beneficiary-register", headers=headers)
    quality = await client.get("/api/v1/reports/estate/quality-check", headers=headers)
    verification = await client.get("/api/v1/reports/estate/verification", headers=headers)
    productivity = await client.get("/api/v1/reports/estate/officer-productivity", headers=headers)
    tracking = await client.get("/api/v1/reports/estate/physical-file-tracking", headers=headers)
    exceptions = await client.get("/api/v1/reports/estate/exceptions", headers=headers)

    assert scanned.status_code == 200, scanned.text
    assert scanned.json()["summary"]["total_scanned_documents"] == 4
    assert scanned.json()["summary"]["files_marked_for_rescan"] == 1
    assert any(item["rescan_required"] for item in scanned.json()["items"])

    assert document_index.status_code == 200
    assert document_index.json()["summary"]["folio_numbers_missing_scanned_documents"] >= 1
    assert document_index.json()["items"][0]["number_of_folio_entries_captured"] == 2

    assert beneficiaries.status_code == 200
    assert beneficiaries.json()["summary"]["rows_with_incomplete_data"] >= 2
    assert beneficiaries.json()["items"][0]["beneficiary_entries_captured"] == 2

    assert quality.status_code == 200
    assert any(item["quality_check_status"] == "Re-scan Required" for item in quality.json()["items"])
    assert any(item["action_required"] for item in quality.json()["items"])

    assert verification.status_code == 200
    assert any(item["verification_status"] == "Verified" for item in verification.json()["items"])
    assert any(item["verification_status"] == "Returned" for item in verification.json()["items"])

    assert productivity.status_code == 200
    assert productivity.json()["items"][0]["files_captured"] == 2
    assert productivity.json()["items"][0]["files_returned_for_correction"] == 1

    assert tracking.status_code == 200
    assert tracking.json()["items"][0]["physical_file_location"] == "Registry Room A"

    assert exceptions.status_code == 200
    exception_types = {item["exception_type"] for item in exceptions.json()["items"]}
    assert "Duplicate Estate File No." in exception_types
    assert "Missing Master's Number" in exception_types
    assert "Poor scan quality" in exception_types
    assert "Folio entry without scanned document" in exception_types
