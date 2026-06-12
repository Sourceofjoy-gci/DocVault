"""Add indexing jobs.

Revision ID: 009_add_indexing_jobs
Revises: 008_add_upload_requests
Create Date: 2026-05-30

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "009_add_indexing_jobs"
down_revision: Union[str, None] = "008_add_upload_requests"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "indexing_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("file_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("file_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(length=30), nullable=False, server_default="ocr"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="queued"),
        sa.Column("error_message", sa.String(length=2048), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_indexing_jobs_file_id", "indexing_jobs", ["file_id"])
    op.create_index("ix_indexing_jobs_status", "indexing_jobs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_indexing_jobs_status", table_name="indexing_jobs")
    op.drop_index("ix_indexing_jobs_file_id", table_name="indexing_jobs")
    op.drop_table("indexing_jobs")
