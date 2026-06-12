"""Add file lifecycle state and retention settings.

Revision ID: 013_add_lifecycle_state
Revises: 012_add_version_metadata
Create Date: 2026-05-30

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "013_add_lifecycle_state"
down_revision: Union[str, None] = "012_add_version_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "file_records",
        sa.Column("lifecycle_state", sa.String(length=50), nullable=False, server_default="active"),
    )
    op.add_column(
        "file_records",
        sa.Column("retention_category_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column("file_records", sa.Column("version_retention_count", sa.Integer(), nullable=True))
    op.add_column("file_records", sa.Column("version_retention_days", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_file_records_retention_category_id",
        "file_records",
        "retention_categories",
        ["retention_category_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_file_records_lifecycle_state", "file_records", ["lifecycle_state"])


def downgrade() -> None:
    op.drop_index("ix_file_records_lifecycle_state", table_name="file_records")
    op.drop_constraint("fk_file_records_retention_category_id", "file_records", type_="foreignkey")
    op.drop_column("file_records", "version_retention_days")
    op.drop_column("file_records", "version_retention_count")
    op.drop_column("file_records", "retention_category_id")
    op.drop_column("file_records", "lifecycle_state")
