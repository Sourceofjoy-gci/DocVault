"""Bound active OCR jobs per immutable file version.

Revision ID: 028_bound_active_ocr_jobs
Revises: 027_separate_system_admin_data_plane
"""

from alembic import op
import sqlalchemy as sa

revision = "028_bound_active_ocr_jobs"
down_revision = "027_separate_system_admin_data_plane"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DELETE FROM indexing_jobs older
        USING indexing_jobs newer
        WHERE older.file_version_id = newer.file_version_id
          AND older.job_type = 'ocr'
          AND newer.job_type = 'ocr'
          AND older.status IN ('queued', 'running')
          AND newer.status IN ('queued', 'running')
          AND (
            older.created_at < newer.created_at
            OR (older.created_at = newer.created_at AND older.id < newer.id)
          )
        """
    )
    op.create_index(
        "uq_active_ocr_job_per_version",
        "indexing_jobs",
        ["file_version_id"],
        unique=True,
        postgresql_where=sa.text("job_type = 'ocr' AND status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_index("uq_active_ocr_job_per_version", table_name="indexing_jobs")
