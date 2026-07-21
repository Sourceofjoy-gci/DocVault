"""Remove the legacy administrator only when its known seed hash is unchanged.

Revision ID: 025_remove_legacy_seed_admin
Revises: 024_add_business_rbac
"""

from typing import Sequence, Union

from alembic import op

revision: str = "025_remove_legacy_seed_admin"
down_revision: Union[str, None] = "024_add_business_rbac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEGACY_HASH = "$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyYuN7sMYC1O"


def upgrade() -> None:
    op.execute(
        "DELETE FROM users WHERE email = 'admin@example.com' "
        f"AND password_hash = '{LEGACY_HASH}'"
    )


def downgrade() -> None:
    # Reintroducing a publicly known credential is never a safe rollback.
    pass
