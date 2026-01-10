"""twofa model név változtatás

Revision ID: 44bff480e42b
Revises: 93c1f3d3db76
Create Date: 2026-01-10 17:45:44.388963

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '44bff480e42b'
down_revision: Union[str, Sequence[str], None] = '93c1f3d3db76'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
