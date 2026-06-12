"""FileVersion model."""

import uuid
import datetime

from sqlalchemy import Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class FileVersion(Base):
    __tablename__ = "file_versions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("file_records.id"))
    version_number: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(String(512))  # MinIO object key
    size_bytes: Mapped[int] = mapped_column(Integer)
    hash_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    change_note: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    restored_from_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("file_versions.id"), nullable=True
    )
    virus_scan_status: Mapped[str | None] = mapped_column(String(50), nullable=True)  # clean, quarantined, scanned
    virus_scan_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    file_record: Mapped["FileRecord"] = relationship(
        back_populates="versions", foreign_keys=[file_id]
    )
    created_by: Mapped["User"] = relationship(back_populates="file_versions")
    restored_from_version: Mapped["FileVersion | None"] = relationship(remote_side=[id])


from app.models.file_record import FileRecord
from app.models.user import User
