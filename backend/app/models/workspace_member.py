"""Workspace membership model."""

import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", name="uq_workspace_members_workspace_user"),
        UniqueConstraint("workspace_id", "group_id", name="uq_workspace_members_workspace_group"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    group_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("groups.id"), nullable=True)
    permission_level: Mapped[str] = mapped_column(String(50), default="viewer")
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.datetime.utcnow
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="memberships")
    user: Mapped["User | None"] = relationship(foreign_keys=[user_id])
    group: Mapped["Group | None"] = relationship(back_populates="workspace_memberships")
    created_by: Mapped["User"] = relationship(foreign_keys=[created_by_id])


from app.models.group import Group
from app.models.user import User
from app.models.workspace import Workspace
