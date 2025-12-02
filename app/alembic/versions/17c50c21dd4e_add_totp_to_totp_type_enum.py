"""Add TOTP to totp_type enum

Revision ID: 17c50c21dd4e
Revises: c2c201d4bd46
Create Date: 2025-11-24 20:59:46.997611

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '17c50c21dd4e'
down_revision: Union[str, Sequence[str], None] = 'c2c201d4bd46'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE totp_type ADD VALUE IF NOT EXISTS 'TOTP'")



def downgrade() -> None:
    """Downgrade schema."""
    pass
