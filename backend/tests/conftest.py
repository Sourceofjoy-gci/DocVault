"""Pytest configuration and fixtures."""

import os
# Disable Celery broker connection attempts during tests
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "1"
os.environ["CELERY_BROKER_URL"] = "memory://"
os.environ["CELERY_RESULT_BACKEND"] = "cache+memory://"
os.environ["OPENSEARCH_SEARCH_ENABLED"] = "false"

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import Column, DateTime, ForeignKey, JSON, Table, UniqueConstraint, delete
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, mapped_column, Mapped, relationship
from sqlalchemy.pool import StaticPool
import uuid
import datetime

from app.main import app as fastapi_app
from app.api.deps import get_db as app_get_db


# Minimal Base for testing — avoids PostgreSQL-only types like JSONB
class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(unique=True, index=True)
    password_hash: Mapped[str] = mapped_column()
    display_name: Mapped[str] = mapped_column()
    role: Mapped[str] = mapped_column(default="editor")
    is_active: Mapped[bool] = mapped_column(default=True)
    must_change_password: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    type: Mapped[str] = mapped_column()
    owner_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class Folder(Base):
    __tablename__ = "folders"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    parent_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column()
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


file_tags = Table(
    "file_tags",
    Base.metadata,
    Column("file_id", ForeignKey("file_records.id"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
)


class FileRecord(Base):
    __tablename__ = "file_records"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    mime_type: Mapped[str] = mapped_column()
    size_bytes: Mapped[int] = mapped_column()
    hash_sha256: Mapped[str] = mapped_column()
    folder_id: Mapped[uuid.UUID] = mapped_column()
    uploaded_by: Mapped[uuid.UUID] = mapped_column()
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    lifecycle_state: Mapped[str] = mapped_column(default="active")
    retention_category_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    version_retention_count: Mapped[int | None] = mapped_column(nullable=True)
    version_retention_days: Mapped[int | None] = mapped_column(nullable=True)
    barcode_value: Mapped[str | None] = mapped_column(unique=True, index=True, nullable=True)
    barcode_format: Mapped[str | None] = mapped_column(nullable=True)
    barcode_detected_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    tags: Mapped[list["Tag"]] = relationship("Tag", secondary=lambda: file_tags)


class FileStar(Base):
    __tablename__ = "file_stars"
    __table_args__ = (
        UniqueConstraint("user_id", "file_id", name="uq_file_stars_user_file"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column()
    file_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class FileVersion(Base):
    __tablename__ = "file_versions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column()
    version_number: Mapped[int] = mapped_column()
    storage_key: Mapped[str] = mapped_column()
    size_bytes: Mapped[int] = mapped_column()
    hash_sha256: Mapped[str] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    change_note: Mapped[str | None] = mapped_column(nullable=True)
    restored_from_version_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    virus_scan_status: Mapped[str | None] = mapped_column(nullable=True)
    virus_scan_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class UploadSession(Base):
    __tablename__ = "upload_sessions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_name: Mapped[str] = mapped_column()
    mime_type: Mapped[str] = mapped_column()
    size_bytes: Mapped[int] = mapped_column()
    folder_id: Mapped[uuid.UUID] = mapped_column()
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    total_chunks: Mapped[int] = mapped_column()
    chunk_size: Mapped[int] = mapped_column()
    uploaded_chunks: Mapped[list[int]] = mapped_column(JSON, default=list)
    metadata_values: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(default="active")
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    completed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class UploadRequest(Base):
    __tablename__ = "upload_requests"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str] = mapped_column(unique=True, index=True)
    title: Mapped[str | None] = mapped_column(nullable=True)
    folder_id: Mapped[uuid.UUID] = mapped_column()
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    expires_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    max_uses: Mapped[int | None] = mapped_column(nullable=True)
    use_count: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    disabled_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class IndexingJob(Base):
    __tablename__ = "indexing_jobs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column()
    file_version_id: Mapped[uuid.UUID] = mapped_column()
    job_type: Mapped[str] = mapped_column(default="ocr")
    status: Mapped[str] = mapped_column(default="queued")
    error_message: Mapped[str | None] = mapped_column(nullable=True)
    extracted_text: Mapped[str | None] = mapped_column(nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    completed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class SavedSearch(Base):
    __tablename__ = "saved_searches"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column()
    name: Mapped[str] = mapped_column()
    query: Mapped[str] = mapped_column(default="")
    filters: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class Comment(Base):
    __tablename__ = "comments"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column()
    author_id: Mapped[uuid.UUID] = mapped_column()
    body: Mapped[str] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column()
    actor_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    type: Mapped[str] = mapped_column()
    resource_type: Mapped[str] = mapped_column()
    resource_id: Mapped[uuid.UUID] = mapped_column()
    message: Mapped[str] = mapped_column()
    is_read: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    read_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class DataProtectionPolicy(Base):
    __tablename__ = "data_protection_policies"
    __table_args__ = (
        UniqueConstraint("resource_type", "resource_id", name="uq_data_protection_resource"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    resource_type: Mapped[str] = mapped_column(default="file")
    resource_id: Mapped[uuid.UUID] = mapped_column()
    downloads_disabled: Mapped[bool] = mapped_column(default=False)
    previews_disabled: Mapped[bool] = mapped_column(default=False)
    reason: Mapped[str | None] = mapped_column(nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class DispositionRecord(Base):
    __tablename__ = "disposition_records"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column()
    retention_category_id: Mapped[uuid.UUID] = mapped_column()
    status: Mapped[str] = mapped_column(default="queued")
    action: Mapped[str] = mapped_column()
    reason: Mapped[str | None] = mapped_column(nullable=True)
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    rejected_by_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    completed_by_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    certificate: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    approved_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    rejected_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    completed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class StorageQuota(Base):
    __tablename__ = "storage_quotas"
    __table_args__ = (
        UniqueConstraint("scope_type", "scope_id", name="uq_storage_quota_scope"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scope_type: Mapped[str] = mapped_column(default="global")
    scope_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    limit_bytes: Mapped[int] = mapped_column()
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class ApiToken(Base):
    __tablename__ = "api_tokens"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column()
    name: Mapped[str] = mapped_column()
    token_hash: Mapped[str] = mapped_column(unique=True, index=True)
    token_prefix: Mapped[str] = mapped_column()
    scopes: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    last_used_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    expires_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column()
    url: Mapped[str] = mapped_column()
    events: Mapped[list[str]] = mapped_column(JSON, default=list)
    secret: Mapped[str] = mapped_column()
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    webhook_id: Mapped[uuid.UUID] = mapped_column()
    event_type: Mapped[str] = mapped_column()
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    signature: Mapped[str] = mapped_column()
    status: Mapped[str] = mapped_column(default="queued")
    attempt_count: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class ImportExportJob(Base):
    __tablename__ = "import_export_jobs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_type: Mapped[str] = mapped_column()
    status: Mapped[str] = mapped_column(default="queued")
    workspace_id: Mapped[uuid.UUID] = mapped_column()
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    artifact: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    completed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class SyncDevice(Base):
    __tablename__ = "sync_devices"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column()
    name: Mapped[str] = mapped_column()
    platform: Mapped[str] = mapped_column()
    selective_sync: Mapped[dict] = mapped_column(JSON, default=dict)
    bandwidth_preference: Mapped[str] = mapped_column(default="wifi_only")
    offline_enabled: Mapped[bool] = mapped_column(default=False)
    is_revoked: Mapped[bool] = mapped_column(default=False)
    last_seen_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class SyncEvent(Base):
    __tablename__ = "sync_events"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column()
    device_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    resource_type: Mapped[str] = mapped_column()
    resource_id: Mapped[uuid.UUID] = mapped_column()
    event_type: Mapped[str] = mapped_column()
    revision: Mapped[int] = mapped_column()
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class BackupJob(Base):
    __tablename__ = "backup_jobs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    operation: Mapped[str] = mapped_column()
    status: Mapped[str] = mapped_column(default="queued")
    source_backup_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    requested_by_id: Mapped[uuid.UUID] = mapped_column()
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    manifest: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    completed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class EstateFile(Base):
    __tablename__ = "estate_files"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column()
    folder_id: Mapped[uuid.UUID] = mapped_column(unique=True, index=True)
    estate_file_no: Mapped[str] = mapped_column(index=True)
    deceased_first_names: Mapped[str] = mapped_column()
    deceased_surname: Mapped[str] = mapped_column()
    deceased_full_name: Mapped[str] = mapped_column(index=True)
    masters_number: Mapped[str | None] = mapped_column(index=True, nullable=True)
    folder_name: Mapped[str] = mapped_column()
    digitisation_status: Mapped[str] = mapped_column(default="draft")
    metadata_payload: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    scan_folders: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
    submitted_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    reviewed_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    verified_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class MetadataField(Base):
    __tablename__ = "metadata_fields"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    field_type: Mapped[str] = mapped_column()
    is_required: Mapped[bool] = mapped_column(default=False)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    validation_rules: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class MetadataValue(Base):
    __tablename__ = "metadata_values"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column()
    field_id: Mapped[uuid.UUID] = mapped_column()
    value: Mapped[dict | str | int | bool | None] = mapped_column(JSON, nullable=True)


class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(unique=True, index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class RetentionCategory(Base):
    __tablename__ = "retention_categories"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    retention_days: Mapped[int] = mapped_column()
    disposal_action: Mapped[str] = mapped_column()
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class LegalHold(Base):
    __tablename__ = "legal_holds"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column()
    reason: Mapped[str | None] = mapped_column(nullable=True)
    placed_by_id: Mapped[uuid.UUID] = mapped_column()
    placed_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    released_at: Mapped[datetime.datetime | None] = mapped_column(nullable=True)


class Group(Base):
    __tablename__ = "groups"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column()
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class GroupMember(Base):
    __tablename__ = "group_members"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column()
    user_id: Mapped[uuid.UUID] = mapped_column()
    added_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column()
    user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    permission_level: Mapped[str] = mapped_column(default="viewer")
    created_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class ResourcePermission(Base):
    __tablename__ = "resource_permissions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    subject_type: Mapped[str] = mapped_column()
    subject_id: Mapped[uuid.UUID] = mapped_column()
    resource_type: Mapped[str] = mapped_column()
    resource_id: Mapped[uuid.UUID] = mapped_column()
    permission_level: Mapped[str] = mapped_column(default="viewer")
    granted_by_id: Mapped[uuid.UUID] = mapped_column()
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    role_name: Mapped[str] = mapped_column(unique=True, index=True)
    slug: Mapped[str] = mapped_column(unique=True, index=True)
    description: Mapped[str] = mapped_column(default="")
    role_level: Mapped[int] = mapped_column(default=0)
    is_system_role: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    permission_key: Mapped[str] = mapped_column(unique=True, index=True)
    permission_name: Mapped[str] = mapped_column()
    module: Mapped[str] = mapped_column(index=True)
    description: Mapped[str] = mapped_column(default="")


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_role_permission"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    role_id: Mapped[uuid.UUID] = mapped_column(index=True)
    permission_id: Mapped[uuid.UUID] = mapped_column(index=True)


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(index=True)
    role_id: Mapped[uuid.UUID] = mapped_column(index=True)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    assigned_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


class UserAccessScope(Base):
    __tablename__ = "user_access_scope"
    __table_args__ = (
        UniqueConstraint("user_id", "scope_type", "office_id", name="uq_user_access_scope_user_type_office"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(index=True)
    scope_type: Mapped[str] = mapped_column(index=True)
    region_id: Mapped[str | None] = mapped_column(nullable=True)
    office_id: Mapped[str | None] = mapped_column(nullable=True)
    assigned_file_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=datetime.datetime.utcnow)
    last_used_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    reuse_detected_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditEntry(Base):
    __tablename__ = "audit_entries"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    action: Mapped[str] = mapped_column()
    resource_type: Mapped[str | None] = mapped_column(nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    ip_address: Mapped[str | None] = mapped_column(nullable=True)
    user_agent: Mapped[str | None] = mapped_column(nullable=True)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(default=datetime.datetime.utcnow)


# Replace app models with our test versions
import app.models
app.models.User = User
app.models.__dict__["User"] = User
app.models.RefreshSession = RefreshSession
app.models.__dict__["RefreshSession"] = RefreshSession
app.models.Workspace = Workspace
app.models.__dict__["Workspace"] = Workspace
app.models.Folder = Folder
app.models.__dict__["Folder"] = Folder
app.models.FileRecord = FileRecord
app.models.__dict__["FileRecord"] = FileRecord
app.models.file_tags = file_tags
app.models.__dict__["file_tags"] = file_tags
app.models.FileVersion = FileVersion
app.models.__dict__["FileVersion"] = FileVersion
app.models.FileStar = FileStar
app.models.__dict__["FileStar"] = FileStar
app.models.UploadSession = UploadSession
app.models.__dict__["UploadSession"] = UploadSession
app.models.UploadRequest = UploadRequest
app.models.__dict__["UploadRequest"] = UploadRequest
app.models.IndexingJob = IndexingJob
app.models.__dict__["IndexingJob"] = IndexingJob
app.models.SavedSearch = SavedSearch
app.models.__dict__["SavedSearch"] = SavedSearch
app.models.Comment = Comment
app.models.__dict__["Comment"] = Comment
app.models.Notification = Notification
app.models.__dict__["Notification"] = Notification
app.models.DataProtectionPolicy = DataProtectionPolicy
app.models.__dict__["DataProtectionPolicy"] = DataProtectionPolicy
app.models.DispositionRecord = DispositionRecord
app.models.__dict__["DispositionRecord"] = DispositionRecord
app.models.StorageQuota = StorageQuota
app.models.__dict__["StorageQuota"] = StorageQuota
app.models.ApiToken = ApiToken
app.models.__dict__["ApiToken"] = ApiToken
app.models.WebhookEndpoint = WebhookEndpoint
app.models.__dict__["WebhookEndpoint"] = WebhookEndpoint
app.models.WebhookDelivery = WebhookDelivery
app.models.__dict__["WebhookDelivery"] = WebhookDelivery
app.models.ImportExportJob = ImportExportJob
app.models.__dict__["ImportExportJob"] = ImportExportJob
app.models.SyncDevice = SyncDevice
app.models.__dict__["SyncDevice"] = SyncDevice
app.models.SyncEvent = SyncEvent
app.models.__dict__["SyncEvent"] = SyncEvent
app.models.BackupJob = BackupJob
app.models.__dict__["BackupJob"] = BackupJob
app.models.EstateFile = EstateFile
app.models.__dict__["EstateFile"] = EstateFile
app.models.MetadataField = MetadataField
app.models.__dict__["MetadataField"] = MetadataField
app.models.MetadataValue = MetadataValue
app.models.__dict__["MetadataValue"] = MetadataValue
app.models.Tag = Tag
app.models.__dict__["Tag"] = Tag
app.models.RetentionCategory = RetentionCategory
app.models.__dict__["RetentionCategory"] = RetentionCategory
app.models.LegalHold = LegalHold
app.models.__dict__["LegalHold"] = LegalHold
app.models.Group = Group
app.models.__dict__["Group"] = Group

import app.api.v1.auth as auth_api
auth_api.User = User
auth_api.__dict__["User"] = User
auth_api.RefreshSession = RefreshSession
auth_api.__dict__["RefreshSession"] = RefreshSession
auth_api.AuditEntry = AuditEntry
auth_api.__dict__["AuditEntry"] = AuditEntry
import app.api.deps as deps_api
deps_api.User = User
deps_api.__dict__["User"] = User
app.models.GroupMember = GroupMember
app.models.__dict__["GroupMember"] = GroupMember
app.models.WorkspaceMember = WorkspaceMember
app.models.__dict__["WorkspaceMember"] = WorkspaceMember
app.models.ResourcePermission = ResourcePermission
app.models.__dict__["ResourcePermission"] = ResourcePermission
app.models.Role = Role
app.models.__dict__["Role"] = Role
app.models.Permission = Permission
app.models.__dict__["Permission"] = Permission
app.models.RolePermission = RolePermission
app.models.__dict__["RolePermission"] = RolePermission
app.models.UserRole = UserRole
app.models.__dict__["UserRole"] = UserRole
app.models.UserAccessScope = UserAccessScope
app.models.__dict__["UserAccessScope"] = UserAccessScope
app.models.AuditEntry = AuditEntry
app.models.__dict__["AuditEntry"] = AuditEntry

# Also patch modules that do "from app.models import X" directly,
# since those imports are resolved when the module first loads (before fixtures run)
import app.api.v1.files as files_api
files_api.User = User
files_api.__dict__["User"] = User
files_api.Folder = Folder
files_api.__dict__["Folder"] = Folder
files_api.FileRecord = FileRecord
files_api.__dict__["FileRecord"] = FileRecord
files_api.FileStar = FileStar
files_api.__dict__["FileStar"] = FileStar
files_api.LegalHold = LegalHold
files_api.__dict__["LegalHold"] = LegalHold
files_api.FileVersion = FileVersion
files_api.__dict__["FileVersion"] = FileVersion

import app.api.v1.uploads as uploads_api
uploads_api.User = User
uploads_api.__dict__["User"] = User
uploads_api.Folder = Folder
uploads_api.__dict__["Folder"] = Folder
uploads_api.FileRecord = FileRecord
uploads_api.__dict__["FileRecord"] = FileRecord
uploads_api.FileVersion = FileVersion
uploads_api.__dict__["FileVersion"] = FileVersion
uploads_api.MetadataValue = MetadataValue
uploads_api.__dict__["MetadataValue"] = MetadataValue
uploads_api.UploadSession = UploadSession
uploads_api.__dict__["UploadSession"] = UploadSession

import app.api.v1.upload_requests as upload_requests_api
upload_requests_api.User = User
upload_requests_api.__dict__["User"] = User
upload_requests_api.Folder = Folder
upload_requests_api.__dict__["Folder"] = Folder
upload_requests_api.FileRecord = FileRecord
upload_requests_api.__dict__["FileRecord"] = FileRecord
upload_requests_api.FileVersion = FileVersion
upload_requests_api.__dict__["FileVersion"] = FileVersion
upload_requests_api.UploadRequest = UploadRequest
upload_requests_api.__dict__["UploadRequest"] = UploadRequest

import app.api.v1.indexing as indexing_api
indexing_api.User = User
indexing_api.__dict__["User"] = User
indexing_api.FileRecord = FileRecord
indexing_api.__dict__["FileRecord"] = FileRecord
indexing_api.FileVersion = FileVersion
indexing_api.__dict__["FileVersion"] = FileVersion
indexing_api.IndexingJob = IndexingJob
indexing_api.__dict__["IndexingJob"] = IndexingJob

import app.api.v1.search as search_api
search_api.User = User
search_api.__dict__["User"] = User
search_api.FileRecord = FileRecord
search_api.__dict__["FileRecord"] = FileRecord
search_api.Folder = Folder
search_api.__dict__["Folder"] = Folder
search_api.SavedSearch = SavedSearch
search_api.__dict__["SavedSearch"] = SavedSearch

import app.api.v1.metadata as metadata_api
metadata_api.User = User
metadata_api.__dict__["User"] = User
metadata_api.Workspace = Workspace
metadata_api.__dict__["Workspace"] = Workspace
metadata_api.MetadataField = MetadataField
metadata_api.__dict__["MetadataField"] = MetadataField
metadata_api.MetadataValue = MetadataValue
metadata_api.__dict__["MetadataValue"] = MetadataValue
metadata_api.FileRecord = FileRecord
metadata_api.__dict__["FileRecord"] = FileRecord

import app.api.v1.tags as tags_api
tags_api.User = User
tags_api.__dict__["User"] = User
tags_api.Tag = Tag
tags_api.__dict__["Tag"] = Tag
tags_api.FileRecord = FileRecord
tags_api.__dict__["FileRecord"] = FileRecord

import app.api.v1.governance as governance_api
governance_api.User = User
governance_api.__dict__["User"] = User
governance_api.Workspace = Workspace
governance_api.__dict__["Workspace"] = Workspace
governance_api.RetentionCategory = RetentionCategory
governance_api.__dict__["RetentionCategory"] = RetentionCategory
governance_api.LegalHold = LegalHold
governance_api.__dict__["LegalHold"] = LegalHold
governance_api.FileRecord = FileRecord
governance_api.__dict__["FileRecord"] = FileRecord

import app.api.v1.estate_files as estate_files_api
estate_files_api.User = User
estate_files_api.__dict__["User"] = User
estate_files_api.Workspace = Workspace
estate_files_api.__dict__["Workspace"] = Workspace
estate_files_api.Folder = Folder
estate_files_api.__dict__["Folder"] = Folder
estate_files_api.EstateFile = EstateFile
estate_files_api.__dict__["EstateFile"] = EstateFile


_test_engine = None
_test_session_maker = None


@pytest_asyncio.fixture(scope="function")
async def db_session():
    """SQLite in-memory database session for testing.

    Uses a module-level engine so all calls to the generator share the same
    in-memory database (StaticPool + :memory: creates a new connection per call
    unless the engine is stored outside the generator).
    """
    global _test_engine, _test_session_maker
    if _test_engine is None:
        _test_engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        async with _test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        _test_session_maker = async_sessionmaker(_test_engine, class_=AsyncSession, expire_on_commit=False)

    async with _test_session_maker() as session:
        yield session


@pytest_asyncio.fixture(scope="function")
async def client(db_session):
    """HTTP client with clean user table before each test."""
    async def override_get_db():
        yield db_session

    fastapi_app.dependency_overrides[app_get_db] = override_get_db

    # Clear all tables to prevent cross-test pollution
    from sqlalchemy import delete as sqla_delete
    await db_session.execute(sqla_delete(UserAccessScope))
    await db_session.execute(sqla_delete(RefreshSession))
    await db_session.execute(sqla_delete(UserRole))
    await db_session.execute(sqla_delete(RolePermission))
    await db_session.execute(sqla_delete(Permission))
    await db_session.execute(sqla_delete(Role))
    await db_session.execute(sqla_delete(ResourcePermission))
    await db_session.execute(sqla_delete(WorkspaceMember))
    await db_session.execute(sqla_delete(GroupMember))
    await db_session.execute(sqla_delete(Group))
    await db_session.execute(sqla_delete(LegalHold))
    await db_session.execute(sqla_delete(FileStar))
    await db_session.execute(file_tags.delete())
    await db_session.execute(sqla_delete(MetadataValue))
    await db_session.execute(sqla_delete(MetadataField))
    await db_session.execute(sqla_delete(Tag))
    await db_session.execute(sqla_delete(RetentionCategory))
    await db_session.execute(sqla_delete(IndexingJob))
    await db_session.execute(sqla_delete(SavedSearch))
    await db_session.execute(sqla_delete(Notification))
    await db_session.execute(sqla_delete(Comment))
    await db_session.execute(sqla_delete(DataProtectionPolicy))
    await db_session.execute(sqla_delete(DispositionRecord))
    await db_session.execute(sqla_delete(StorageQuota))
    await db_session.execute(sqla_delete(ApiToken))
    await db_session.execute(sqla_delete(WebhookDelivery))
    await db_session.execute(sqla_delete(WebhookEndpoint))
    await db_session.execute(sqla_delete(ImportExportJob))
    await db_session.execute(sqla_delete(SyncEvent))
    await db_session.execute(sqla_delete(SyncDevice))
    await db_session.execute(sqla_delete(BackupJob))
    await db_session.execute(sqla_delete(UploadRequest))
    await db_session.execute(sqla_delete(UploadSession))
    await db_session.execute(sqla_delete(FileVersion))
    await db_session.execute(sqla_delete(FileRecord))
    await db_session.execute(sqla_delete(EstateFile))
    await db_session.execute(sqla_delete(Folder))
    await db_session.execute(sqla_delete(Workspace))
    await db_session.execute(sqla_delete(AuditEntry))
    await db_session.execute(delete(User))
    await db_session.commit()

    async with AsyncClient(transport=ASGITransport(app=fastapi_app), base_url="http://test") as ac:
        yield ac

    fastapi_app.dependency_overrides.clear()
