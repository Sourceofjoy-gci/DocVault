"""FileRecord model."""

import uuid

from sqlalchemy import String, Integer, Boolean, DateTime, ForeignKey, Table, Column
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import JSONB, UUID
import datetime

from app.models import Base


# Association table for many-to-many FileRecord <-> Tag
file_tags = Table(
    "file_tags",
    Base.metadata,
    Column("file_id", UUID(as_uuid=True), ForeignKey("file_records.id"), primary_key=True),
    Column("tag_id", UUID(as_uuid=True), ForeignKey("tags.id"), primary_key=True),
)


class FileRecord(Base):
    __tablename__ = "file_records"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    hash_sha256: Mapped[str] = mapped_column(String(64), index=True)
    folder_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("folders.id"))
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("file_versions.id"), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lifecycle_state: Mapped[str] = mapped_column(String(50), default="active")
    retention_category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("retention_categories.id"), nullable=True
    )
    version_retention_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    version_retention_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    barcode_value: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)
    barcode_format: Mapped[str | None] = mapped_column(String(50), nullable=True)
    barcode_detected_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    folder: Mapped["Folder"] = relationship(back_populates="files")
    uploaded_by_user: Mapped["User"] = relationship(back_populates="files")
    versions: Mapped[list["FileVersion"]] = relationship(
        back_populates="file_record", foreign_keys="FileVersion.file_id"
    )
    metadata_values: Mapped[list["MetadataValue"]] = relationship(back_populates="file")
    tags: Mapped[list["Tag"]] = relationship(secondary=file_tags)
    legal_holds: Mapped[list["LegalHold"]] = relationship(back_populates="file")
    stars: Mapped[list["FileStar"]] = relationship(back_populates="file")


from app.models.folder import Folder
from app.models.user import User
from app.models.file_version import FileVersion
from app.models.metadata_value import MetadataValue
from app.models.tag import Tag
from app.models.legal_hold import LegalHold
from app.models.file_star import FileStar
