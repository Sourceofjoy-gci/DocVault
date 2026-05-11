"""LegalHold model."""

import uuid
import datetime

from sqlalchemy import String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class LegalHold(Base):
    __tablename__ = "legal_holds"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("file_records.id"))
    reason: Mapped[str] = mapped_column(String(1024))
    placed_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    placed_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )
    released_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    file: Mapped["FileRecord"] = relationship(back_populates="legal_holds")
    placed_by: Mapped["User"] = relationship(back_populates="legal_holds_placed")


from app.models.file_record import FileRecord
from app.models.user import User