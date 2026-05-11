"""MetadataField model."""

import uuid
import datetime

from sqlalchemy import String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import JSONB

from app.models import Base


class MetadataField(Base):
    __tablename__ = "metadata_fields"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255))
    field_type: Mapped[str] = mapped_column(String(50))  # text, date, select, number, bool
    is_required: Mapped[bool] = mapped_column(Boolean, default=False)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workspaces.id"), nullable=True
    )
    validation_rules: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )

    workspace: Mapped["Workspace | None"] = relationship(back_populates="metadata_fields")
    values: Mapped[list["MetadataValue"]] = relationship(back_populates="field")


from app.models.workspace import Workspace
from app.models.metadata_value import MetadataValue