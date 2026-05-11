"""MetadataValue model."""

import uuid

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import JSONB

from app.models import Base


class MetadataValue(Base):
    __tablename__ = "metadata_values"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("file_records.id"))
    field_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("metadata_fields.id"))
    value: Mapped[dict | str | int | bool | None] = mapped_column(JSONB, nullable=True)

    file: Mapped["FileRecord"] = relationship(back_populates="metadata_values")
    field: Mapped["MetadataField"] = relationship(back_populates="values")


from app.models.file_record import FileRecord
from app.models.metadata_field import MetadataField