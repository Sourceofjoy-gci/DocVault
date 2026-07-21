"""Indexing/OCR job model."""

import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class IndexingJob(Base):
    __tablename__ = "indexing_jobs"
    __table_args__ = (
        Index(
            "uq_active_ocr_job_per_version",
            "file_version_id",
            unique=True,
            postgresql_where=text("job_type = 'ocr' AND status IN ('queued', 'running')"),
            sqlite_where=text("job_type = 'ocr' AND status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("file_records.id"))
    file_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("file_versions.id"))
    job_type: Mapped[str] = mapped_column(String(30), default="ocr")
    status: Mapped[str] = mapped_column(String(30), default="queued")
    error_message: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    extracted_text: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )
    completed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    file: Mapped["FileRecord"] = relationship()
    file_version: Mapped["FileVersion"] = relationship()


from app.models.file_record import FileRecord
from app.models.file_version import FileVersion
