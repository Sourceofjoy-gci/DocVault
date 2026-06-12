"""Data protection policy model."""

import datetime
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class DataProtectionPolicy(Base):
    __tablename__ = "data_protection_policies"
    __table_args__ = (
        UniqueConstraint("resource_type", "resource_id", name="uq_data_protection_resource"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    resource_type: Mapped[str] = mapped_column(String(50), default="file")
    resource_id: Mapped[uuid.UUID] = mapped_column(index=True)
    downloads_disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    previews_disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True), default=datetime.datetime.utcnow)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )

    created_by: Mapped["User"] = relationship()


from app.models.user import User
