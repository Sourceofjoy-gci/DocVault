"""Align migrations with current models.

Revision ID: 004_schema_alignment
Revises: 003_permission_foundation
Create Date: 2026-05-29

"""

from typing import Sequence, Union

from alembic import op

revision: str = "004_schema_alignment"
down_revision: Union[str, None] = "003_permission_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE workspaces ADD COLUMN IF NOT EXISTS is_deleted BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE workspaces ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITH TIME ZONE NULL")
    op.execute("ALTER TABLE file_versions ADD COLUMN IF NOT EXISTS virus_scan_status VARCHAR(50) NULL")
    op.execute("ALTER TABLE file_versions ADD COLUMN IF NOT EXISTS virus_scan_at TIMESTAMP WITH TIME ZONE NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE file_versions DROP COLUMN IF EXISTS virus_scan_at")
    op.execute("ALTER TABLE file_versions DROP COLUMN IF EXISTS virus_scan_status")
    op.execute("ALTER TABLE workspaces DROP COLUMN IF EXISTS deleted_at")
    op.execute("ALTER TABLE workspaces DROP COLUMN IF EXISTS is_deleted")
