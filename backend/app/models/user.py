"""User model."""

import uuid
import datetime

from sqlalchemy import String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(50), default="editor")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )

    workspaces: Mapped[list["Workspace"]] = relationship(
        back_populates="owner", foreign_keys="Workspace.owner_id"
    )
    files: Mapped[list["FileRecord"]] = relationship(back_populates="uploaded_by_user")
    audit_entries: Mapped[list["AuditEntry"]] = relationship(back_populates="user")
    created_folders: Mapped[list["Folder"]] = relationship(
        foreign_keys="Folder.created_by_id", back_populates="created_by"
    )
    file_versions: Mapped[list["FileVersion"]] = relationship(back_populates="created_by")
    legal_holds_placed: Mapped[list["LegalHold"]] = relationship(back_populates="placed_by")
    granted_permissions: Mapped[list["ResourcePermission"]] = relationship(
        back_populates="granted_by", foreign_keys="ResourcePermission.granted_by_id"
    )
    file_stars: Mapped[list["FileStar"]] = relationship(back_populates="user")


from app.models.workspace import Workspace
from app.models.folder import Folder
from app.models.file_record import FileRecord
from app.models.file_version import FileVersion
from app.models.metadata_field import MetadataField
from app.models.metadata_value import MetadataValue
from app.models.tag import Tag
from app.models.audit_entry import AuditEntry
from app.models.retention_category import RetentionCategory
from app.models.legal_hold import LegalHold
from app.models.resource_permission import ResourcePermission
from app.models.file_star import FileStar
