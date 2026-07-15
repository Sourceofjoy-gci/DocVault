"""Separate technical administrators from document data-plane authority.

Revision ID: 027_separate_system_admin_data_plane
Revises: 026_add_refresh_sessions
"""

from alembic import op
import sqlalchemy as sa


revision = "027_separate_system_admin_data_plane"
down_revision = "026_add_refresh_sessions"
branch_labels = None
depends_on = None


TECHNICAL_PERMISSION_KEYS = (
    "users.view",
    "users.create",
    "users.edit",
    "users.deactivate",
    "users.delete",
    "roles.assign",
    "roles.manage",
    "audit.view",
    "settings.manage",
    "reports.access_control",
)


def _quoted_permissions() -> str:
    return ", ".join(f"'{key}'" for key in TECHNICAL_PERMISSION_KEYS)


def upgrade() -> None:
    op.execute(
        sa.text(
            f"""
            DELETE FROM role_permissions AS rp
            USING roles AS r, permissions AS p
            WHERE rp.role_id = r.id
              AND rp.permission_id = p.id
              AND r.slug = 'system_administrator'
              AND p.permission_key NOT IN ({_quoted_permissions()})
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT r.id, p.id
            FROM roles AS r
            CROSS JOIN permissions AS p
            WHERE r.slug = 'system_administrator'
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        )
    )
