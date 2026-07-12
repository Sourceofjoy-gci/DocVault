"""Add business RBAC for estate digitisation.

Revision ID: 024_add_business_rbac
Revises: 023_add_estate_files
Create Date: 2026-06-17
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "024_add_business_rbac"
down_revision = "023_add_estate_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("role_name", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("role_level", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_system_role", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.UniqueConstraint("role_name", name="uq_roles_role_name"),
        sa.UniqueConstraint("slug", name="uq_roles_slug"),
    )
    op.create_index("ix_roles_role_name", "roles", ["role_name"])
    op.create_index("ix_roles_slug", "roles", ["slug"])

    op.create_table(
        "permissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("permission_key", sa.String(length=120), nullable=False),
        sa.Column("permission_name", sa.String(length=160), nullable=False),
        sa.Column("module", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False, server_default=""),
        sa.UniqueConstraint("permission_key", name="uq_permissions_permission_key"),
    )
    op.create_index("ix_permissions_permission_key", "permissions", ["permission_key"])
    op.create_index("ix_permissions_module", "permissions", ["module"])

    op.create_table(
        "role_permissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"]),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_role_permission"),
    )
    op.create_index("ix_role_permissions_role_id", "role_permissions", ["role_id"])
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])

    op.create_table(
        "user_roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assigned_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
        sa.ForeignKeyConstraint(["assigned_by"], ["users.id"]),
        sa.UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),
    )
    op.create_index("ix_user_roles_user_id", "user_roles", ["user_id"])
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])

    op.create_table(
        "user_access_scope",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope_type", sa.String(length=50), nullable=False),
        sa.Column("region_id", sa.String(length=120), nullable=True),
        sa.Column("office_id", sa.String(length=120), nullable=True),
        sa.Column("assigned_file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_index("ix_user_access_scope_user_id", "user_access_scope", ["user_id"])
    op.create_index("ix_user_access_scope_scope_type", "user_access_scope", ["scope_type"])

    op.add_column("estate_files", sa.Column("assigned_to_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("estate_files", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("estate_files", sa.Column("reviewed_by_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("estate_files", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("estate_files", sa.Column("verified_by_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("estate_files", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_estate_files_assigned_to_id_users", "estate_files", "users", ["assigned_to_id"], ["id"])
    op.create_foreign_key("fk_estate_files_reviewed_by_id_users", "estate_files", "users", ["reviewed_by_id"], ["id"])
    op.create_foreign_key("fk_estate_files_verified_by_id_users", "estate_files", "users", ["verified_by_id"], ["id"])
    op.create_index("ix_estate_files_assigned_to_id", "estate_files", ["assigned_to_id"])


def downgrade() -> None:
    op.drop_index("ix_estate_files_assigned_to_id", table_name="estate_files")
    op.drop_constraint("fk_estate_files_verified_by_id_users", "estate_files", type_="foreignkey")
    op.drop_constraint("fk_estate_files_reviewed_by_id_users", "estate_files", type_="foreignkey")
    op.drop_constraint("fk_estate_files_assigned_to_id_users", "estate_files", type_="foreignkey")
    op.drop_column("estate_files", "verified_at")
    op.drop_column("estate_files", "verified_by_id")
    op.drop_column("estate_files", "reviewed_at")
    op.drop_column("estate_files", "reviewed_by_id")
    op.drop_column("estate_files", "submitted_at")
    op.drop_column("estate_files", "assigned_to_id")
    op.drop_index("ix_user_access_scope_scope_type", table_name="user_access_scope")
    op.drop_index("ix_user_access_scope_user_id", table_name="user_access_scope")
    op.drop_table("user_access_scope")
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    op.drop_index("ix_user_roles_user_id", table_name="user_roles")
    op.drop_table("user_roles")
    op.drop_index("ix_role_permissions_permission_id", table_name="role_permissions")
    op.drop_index("ix_role_permissions_role_id", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_index("ix_permissions_module", table_name="permissions")
    op.drop_index("ix_permissions_permission_key", table_name="permissions")
    op.drop_table("permissions")
    op.drop_index("ix_roles_slug", table_name="roles")
    op.drop_index("ix_roles_role_name", table_name="roles")
    op.drop_table("roles")
