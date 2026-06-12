"""Add per-user starred files.

Revision ID: 006_add_file_stars
Revises: 005_backfill_default_workspaces
Create Date: 2026-05-30

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "006_add_file_stars"
down_revision: Union[str, None] = "005_backfill_default_workspaces"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "file_stars",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("uuid_generate_v4()"),
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("file_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "file_id", name="uq_file_stars_user_file"),
    )
    op.create_index("ix_file_stars_user_id", "file_stars", ["user_id"])
    op.create_index("ix_file_stars_file_id", "file_stars", ["file_id"])


def downgrade() -> None:
    op.drop_index("ix_file_stars_file_id", table_name="file_stars")
    op.drop_index("ix_file_stars_user_id", table_name="file_stars")
    op.drop_table("file_stars")
