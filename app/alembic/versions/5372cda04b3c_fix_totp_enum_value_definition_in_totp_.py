"""Fix TOTP enum value definition in totp_type

Revision ID: 5372cda04b3c
Revises: 17c50c21dd4e
Create Date: 2025-11-24 21:06:56.420149

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5372cda04b3c'
down_revision: Union[str, Sequence[str], None] = '17c50c21dd4e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
