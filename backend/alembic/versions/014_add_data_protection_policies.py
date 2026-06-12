"""Add data protection policies.

Revision ID: 014_add_data_protection_policies
Revises: 013_add_lifecycle_state
Create Date: 2026-05-30

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "014_add_data_protection_policies"
down_revision: Union[str, None] = "013_add_lifecycle_state"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_protection_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("resource_type", sa.String(length=50), nullable=False, server_default="file"),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("downloads_disabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("previews_disabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reason", sa.String(length=1000), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("resource_type", "resource_id", name="uq_data_protection_resource"),
    )
    op.create_index("ix_data_protection_policies_resource_id", "data_protection_policies", ["resource_id"])


def downgrade() -> None:
    op.drop_index("ix_data_protection_policies_resource_id", table_name="data_protection_policies")
    op.drop_table("data_protection_policies")
