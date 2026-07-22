"""Worker recovery and fail-closed state-machine regressions."""

import datetime
import io
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

import app.models as models
from app.services.malware_scanner import MalwareScanResult
from app.tasks import files as file_tasks


class SessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *_args):
        return False


async def uploaded_file(client: AsyncClient, email: str) -> tuple[dict, dict]:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "Recovery"},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "password123"}
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    workspace = await client.post(
        "/api/v1/workspaces", json={"name": "Recovery", "type": "personal"}, headers=headers
    )
    folder = await client.post(
        "/api/v1/folders",
        json={"name": "Recovery", "workspace_id": workspace.json()["id"]},
        headers=headers,
    )
    upload = await client.post(
        "/api/v1/files/upload",
        files={"file": ("recovery.txt", io.BytesIO(b"safe"), "text/plain")},
        data={"folder_id": folder.json()["id"]},
        headers=headers,
    )
    return headers, upload.json()


@pytest.fixture
def recovery_storage(monkeypatch):
    class Storage:
        def put_object(self, **_kwargs):
            return None

    monkeypatch.setattr("app.api.v1.files.get_minio_client", lambda: Storage())
    monkeypatch.setattr("app.api.v1.files.get_bucket", lambda: "docuvault")


@pytest.mark.asyncio
async def test_terminal_malware_verdict_is_not_reclaimed(
    client: AsyncClient, db_session, recovery_storage, monkeypatch
):
    _, uploaded = await uploaded_file(client, "terminal-scan@test.com")
    version = (
        await db_session.execute(
            select(models.FileVersion).where(
                models.FileVersion.id == uuid.UUID(uploaded["current_version_id"])
            )
        )
    ).scalar_one()
    version.virus_scan_status = "infected"
    await db_session.commit()
    called = False

    def unexpected_scan(_key):
        nonlocal called
        called = True
        return MalwareScanResult(status="clean")

    monkeypatch.setattr(file_tasks, "task_session_maker", lambda: SessionContext(db_session))
    monkeypatch.setattr(file_tasks, "_scan_storage_object", unexpected_scan)

    result = await file_tasks._scan_file_version(str(version.id))

    assert result["scan_result"] == "infected"
    assert called is False


@pytest.mark.asyncio
async def test_old_version_clean_retry_does_not_release_infected_current_version(
    client: AsyncClient, db_session, recovery_storage, monkeypatch
):
    _, uploaded = await uploaded_file(client, "old-version-scan@test.com")
    file_record = (
        await db_session.execute(
            select(models.FileRecord).where(models.FileRecord.id == uuid.UUID(uploaded["id"]))
        )
    ).scalar_one()
    old_version = (
        await db_session.execute(
            select(models.FileVersion).where(
                models.FileVersion.id == uuid.UUID(uploaded["current_version_id"])
            )
        )
    ).scalar_one()
    old_version.virus_scan_status = "scan_error"
    current_version = models.FileVersion(
        file_id=file_record.id,
        version_number=2,
        storage_key=f"{file_record.id}/2",
        size_bytes=old_version.size_bytes,
        hash_sha256=old_version.hash_sha256,
        created_by_id=old_version.created_by_id,
        virus_scan_status="infected",
    )
    db_session.add(current_version)
    await db_session.flush()
    file_record.current_version_id = current_version.id
    file_record.lifecycle_state = "quarantined"
    await db_session.commit()
    monkeypatch.setattr(file_tasks, "task_session_maker", lambda: SessionContext(db_session))
    monkeypatch.setattr(
        file_tasks, "_scan_storage_object", lambda _key: MalwareScanResult(status="clean")
    )

    await file_tasks._scan_file_version(str(old_version.id))
    await db_session.refresh(file_record)
    await db_session.refresh(old_version)

    assert old_version.virus_scan_status == "clean"
    assert file_record.lifecycle_state == "quarantined"


@pytest.mark.asyncio
async def test_external_scan_starts_without_idle_database_transaction(
    client: AsyncClient, db_session, recovery_storage, monkeypatch
):
    _, uploaded = await uploaded_file(client, "scan-transaction@test.com")
    version = (
        await db_session.execute(
            select(models.FileVersion).where(
                models.FileVersion.id == uuid.UUID(uploaded["current_version_id"])
            )
        )
    ).scalar_one()
    await db_session.commit()
    transaction_states: list[bool] = []

    def scan_without_holding_transaction(_key):
        transaction_states.append(db_session.in_transaction())
        return MalwareScanResult(status="clean")

    monkeypatch.setattr(file_tasks, "task_session_maker", lambda: SessionContext(db_session))
    monkeypatch.setattr(file_tasks, "_scan_storage_object", scan_without_holding_transaction)

    result = await file_tasks._scan_file_version(str(version.id))

    assert result["scan_result"] == "clean"
    assert transaction_states == [False]


@pytest.mark.asyncio
async def test_reconciler_recovers_stale_scanning_verdict(
    client: AsyncClient, db_session, recovery_storage, monkeypatch
):
    _, uploaded = await uploaded_file(client, "stale-scan@test.com")
    version = (
        await db_session.execute(
            select(models.FileVersion).where(
                models.FileVersion.id == uuid.UUID(uploaded["current_version_id"])
            )
        )
    ).scalar_one()
    version.virus_scan_status = "scanning"
    version.virus_scan_at = datetime.datetime.utcnow() - datetime.timedelta(hours=1)
    await db_session.commit()
    monkeypatch.setattr(file_tasks, "task_session_maker", lambda: SessionContext(db_session))

    recovered = await file_tasks._stale_malware_scan_ids()
    await db_session.refresh(version)

    assert str(version.id) in recovered
    assert version.virus_scan_status == "scan_error"


@pytest.mark.asyncio
async def test_reconciler_requeues_stale_running_ocr_job(
    client: AsyncClient, db_session, recovery_storage, monkeypatch
):
    _, uploaded = await uploaded_file(client, "stale-ocr@test.com")
    version = (
        await db_session.execute(
            select(models.FileVersion).where(
                models.FileVersion.id == uuid.UUID(uploaded["current_version_id"])
            )
        )
    ).scalar_one()
    job = models.IndexingJob(
        file_id=version.file_id,
        file_version_id=version.id,
        job_type="ocr",
        status="running",
        created_by_id=version.created_by_id,
        updated_at=datetime.datetime.utcnow() - datetime.timedelta(hours=1),
    )
    db_session.add(job)
    await db_session.commit()
    monkeypatch.setattr(file_tasks, "task_session_maker", lambda: SessionContext(db_session))

    recovered = await file_tasks._stale_ocr_job_ids()
    await db_session.refresh(job)

    assert str(job.id) in recovered
    assert job.status == "queued"
