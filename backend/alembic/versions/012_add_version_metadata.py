"""Add version restore metadata.

Revision ID: 012_add_version_metadata
Revises: 011_add_collaboration
Create Date: 2026-05-30

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "012_add_version_metadata"
down_revision: Union[str, None] = "011_add_collaboration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "file_versions",
        sa.Column("restored_from_version_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_file_versions_restored_from_version_id",
        "file_versions",
        "file_versions",
        ["restored_from_version_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_file_versions_restored_from_version_id", "file_versions", type_="foreignkey")
    op.drop_column("file_versions", "restored_from_version_id")
