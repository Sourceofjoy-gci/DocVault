"""Seed admin user.

Revision ID: 002_seed_admin_user
Revises: 001_initial_schema
Create Date: 2026-05-11

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "002_seed_admin_user"
down_revision: Union[str, None] = "001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # admin@example.com / admin123
    # password_hash is bcrypt hash of "admin123"
    # generated with: passlib.hash.bcrypt.hash("admin123")
    op.execute(
        """
        INSERT INTO users (id, email, password_hash, display_name, role, is_active, created_at, updated_at)
        VALUES (
            uuid_generate_v4(),
            'admin@example.com',
            '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyYuN7sMYC1O',
            'Admin User',
            'admin',
            true,
            NOW(),
            NOW()
        )
        ON CONFLICT (email) DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM users WHERE email = 'admin@example.com'")