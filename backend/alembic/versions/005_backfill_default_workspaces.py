"""Backfill default personal workspaces.

Revision ID: 005_backfill_default_workspaces
Revises: 004_schema_alignment
Create Date: 2026-05-29

"""

from typing import Sequence, Union

from alembic import op

revision: str = "005_backfill_default_workspaces"
down_revision: Union[str, None] = "004_schema_alignment"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO workspaces (id, name, type, owner_id, created_at, is_deleted)
        SELECT uuid_generate_v4(), 'My Workspace', 'personal', users.id, NOW(), false
        FROM users
        WHERE NOT EXISTS (
            SELECT 1
            FROM workspaces
            WHERE workspaces.owner_id = users.id
              AND COALESCE(workspaces.is_deleted, false) = false
        )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM workspaces
        WHERE name = 'My Workspace'
          AND type = 'personal'
          AND NOT EXISTS (
              SELECT 1 FROM folders WHERE folders.workspace_id = workspaces.id
          )
        """
    )
