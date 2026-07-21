"""All SQLAlchemy models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from app.models.user import User
from app.models.workspace import Workspace
from app.models.folder import Folder
from app.models.file_record import FileRecord, file_tags
from app.models.file_version import FileVersion
from app.models.metadata_field import MetadataField
from app.models.metadata_value import MetadataValue
from app.models.tag import Tag
from app.models.audit_entry import AuditEntry
from app.models.retention_category import RetentionCategory
from app.models.legal_hold import LegalHold
from app.models.group import Group
from app.models.group_member import GroupMember
from app.models.workspace_member import WorkspaceMember
from app.models.resource_permission import ResourcePermission
from app.models.file_star import FileStar
from app.models.upload_session import UploadSession
from app.models.upload_request import UploadRequest
from app.models.indexing_job import IndexingJob
from app.models.saved_search import SavedSearch
from app.models.comment import Comment
from app.models.notification import Notification
from app.models.data_protection_policy import DataProtectionPolicy
from app.models.disposition import DispositionRecord
from app.models.quota import StorageQuota
from app.models.api_token import ApiToken
from app.models.webhook import WebhookEndpoint, WebhookDelivery
from app.models.import_export_job import ImportExportJob
from app.models.sync_device import SyncDevice
from app.models.sync_event import SyncEvent
from app.models.backup_job import BackupJob
from app.models.estate_file import EstateFile
from app.models.rbac import Role, Permission, RolePermission, UserRole, UserAccessScope
from app.models.refresh_session import RefreshSession

__all__ = [
    "Base",
    "User",
    "Workspace",
    "Folder",
    "FileRecord",
    "file_tags",
    "FileVersion",
    "MetadataField",
    "MetadataValue",
    "Tag",
    "AuditEntry",
    "RetentionCategory",
    "LegalHold",
    "Group",
    "GroupMember",
    "WorkspaceMember",
    "ResourcePermission",
    "FileStar",
    "UploadSession",
    "UploadRequest",
    "IndexingJob",
    "SavedSearch",
    "Comment",
    "Notification",
    "DataProtectionPolicy",
    "DispositionRecord",
    "StorageQuota",
    "ApiToken",
    "WebhookEndpoint",
    "WebhookDelivery",
    "ImportExportJob",
    "SyncDevice",
    "SyncEvent",
    "BackupJob",
    "EstateFile",
    "Role",
    "Permission",
    "RolePermission",
    "UserRole",
    "UserAccessScope",
    "RefreshSession",
]
