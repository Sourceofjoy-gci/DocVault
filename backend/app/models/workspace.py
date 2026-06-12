"""Workspace model."""

import uuid
import datetime

from sqlalchemy import String, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255))
    type: Mapped[str] = mapped_column(String(50))  # personal, team, department, records, archived
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner: Mapped["User"] = relationship(back_populates="workspaces", foreign_keys=[owner_id])
    folders: Mapped[list["Folder"]] = relationship(back_populates="workspace")
    retention_categories: Mapped[list["RetentionCategory"]] = relationship(back_populates="workspace")
    metadata_fields: Mapped[list["MetadataField"]] = relationship(back_populates="workspace")
    memberships: Mapped[list["WorkspaceMember"]] = relationship(back_populates="workspace")


from app.models.user import User
from app.models.folder import Folder
from app.models.retention_category import RetentionCategory
from app.models.metadata_field import MetadataField
from app.models.workspace_member import WorkspaceMember
