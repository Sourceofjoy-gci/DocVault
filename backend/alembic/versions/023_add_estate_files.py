"""Add estate file digitisation metadata.

Revision ID: 023_add_estate_files
Revises: 022_add_backup_jobs
Create Date: 2026-06-12
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "023_add_estate_files"
down_revision = "022_add_backup_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "estate_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("folder_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("estate_file_no", sa.String(length=120), nullable=False),
        sa.Column("deceased_first_names", sa.String(length=255), nullable=False),
        sa.Column("deceased_surname", sa.String(length=255), nullable=False),
        sa.Column("deceased_full_name", sa.String(length=512), nullable=False),
        sa.Column("masters_number", sa.String(length=120), nullable=True),
        sa.Column("folder_name", sa.String(length=255), nullable=False),
        sa.Column("digitisation_status", sa.String(length=50), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("scan_folders", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["folder_id"], ["folders.id"]),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("folder_id"),
    )
    op.create_index("ix_estate_files_workspace_id", "estate_files", ["workspace_id"])
    op.create_index("ix_estate_files_folder_id", "estate_files", ["folder_id"])
    op.create_index("ix_estate_files_estate_file_no", "estate_files", ["estate_file_no"])
    op.create_index("ix_estate_files_deceased_full_name", "estate_files", ["deceased_full_name"])
    op.create_index("ix_estate_files_masters_number", "estate_files", ["masters_number"])


def downgrade() -> None:
    op.drop_index("ix_estate_files_masters_number", table_name="estate_files")
    op.drop_index("ix_estate_files_deceased_full_name", table_name="estate_files")
    op.drop_index("ix_estate_files_estate_file_no", table_name="estate_files")
    op.drop_index("ix_estate_files_folder_id", table_name="estate_files")
    op.drop_index("ix_estate_files_workspace_id", table_name="estate_files")
    op.drop_table("estate_files")
