"""RetentionCategory model."""

import uuid
import datetime

from sqlalchemy import String, Integer, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class RetentionCategory(Base):
    __tablename__ = "retention_categories"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255))
    retention_days: Mapped[int] = mapped_column(Integer)
    disposal_action: Mapped[str] = mapped_column(String(50))  # archive, delete, review
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workspaces.id"), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )

    workspace: Mapped["Workspace | None"] = relationship(back_populates="retention_categories")


from app.models.workspace import Workspace