"""add SPRINT_CHANGED to task_history_action_type enum

Revision ID: 05456f53ad29
Revises: 4af208f4a2e6
Create Date: 2026-08-27 00:00:01.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "05456f53ad29"
down_revision: Union[str, Sequence[str], None] = "4af208f4a2e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE task_history_action_type ADD VALUE IF NOT EXISTS 'SPRINT_CHANGED'")


def downgrade() -> None:
    """Downgrade schema."""
    pass
