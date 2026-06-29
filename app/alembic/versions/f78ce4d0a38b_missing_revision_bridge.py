"""compatibility bridge for a missing revision

Revision ID: f78ce4d0a38b
Revises: b7d2c4f1a901
Create Date: 2026-05-02 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "f78ce4d0a38b"
down_revision: Union[str, Sequence[str], None] = "b7d2c4f1a901"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """No-op bridge for a missing historical revision."""


def downgrade() -> None:
    """No-op bridge for a missing historical revision."""
