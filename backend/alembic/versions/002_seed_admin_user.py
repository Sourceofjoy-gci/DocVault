"""Reserved migration (historically seeded an unsafe development administrator).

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
    # Production administrators must be provisioned through the documented,
    # audited bootstrap procedure with an externally generated credential.
    pass


def downgrade() -> None:
    pass
