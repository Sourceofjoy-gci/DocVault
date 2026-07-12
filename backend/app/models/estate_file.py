"""Estate file digitisation metadata model."""

import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class EstateFile(Base):
    __tablename__ = "estate_files"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    folder_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("folders.id"), index=True, unique=True)
    estate_file_no: Mapped[str] = mapped_column(String(120), index=True)
    deceased_first_names: Mapped[str] = mapped_column(String(255))
    deceased_surname: Mapped[str] = mapped_column(String(255))
    deceased_full_name: Mapped[str] = mapped_column(String(512), index=True)
    masters_number: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    folder_name: Mapped[str] = mapped_column(String(255))
    digitisation_status: Mapped[str] = mapped_column(String(50), default="draft")
    metadata_payload: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    scan_folders: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    submitted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )

    workspace: Mapped["Workspace"] = relationship()
    folder: Mapped["Folder"] = relationship()
    created_by: Mapped["User"] = relationship(foreign_keys=[created_by_id])
    updated_by: Mapped["User | None"] = relationship(foreign_keys=[updated_by_id])
    assigned_to: Mapped["User | None"] = relationship(foreign_keys=[assigned_to_id])
    reviewed_by: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by_id])
    verified_by: Mapped["User | None"] = relationship(foreign_keys=[verified_by_id])


from app.models.folder import Folder
from app.models.user import User
from app.models.workspace import Workspace
