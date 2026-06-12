"""Add file barcode metadata.

Revision ID: 016_add_file_barcodes
Revises: 015_add_disposition
Create Date: 2026-05-30
"""

from alembic import op
import sqlalchemy as sa


revision = "016_add_file_barcodes"
down_revision = "015_add_disposition"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("file_records", sa.Column("barcode_value", sa.String(length=255), nullable=True))
    op.add_column("file_records", sa.Column("barcode_format", sa.String(length=50), nullable=True))
    op.add_column("file_records", sa.Column("barcode_detected_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_file_records_barcode_value", "file_records", ["barcode_value"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_file_records_barcode_value", table_name="file_records")
    op.drop_column("file_records", "barcode_detected_at")
    op.drop_column("file_records", "barcode_format")
    op.drop_column("file_records", "barcode_value")
