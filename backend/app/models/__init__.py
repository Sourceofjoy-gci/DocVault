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
]