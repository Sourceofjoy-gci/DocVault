"""Per-user starred file marker."""

import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class FileStar(Base):
    __tablename__ = "file_stars"
    __table_args__ = (
        UniqueConstraint("user_id", "file_id", name="uq_file_stars_user_file"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("file_records.id"), index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )

    user: Mapped["User"] = relationship(back_populates="file_stars")
    file: Mapped["FileRecord"] = relationship(back_populates="stars")


from app.models.file_record import FileRecord
from app.models.user import User
