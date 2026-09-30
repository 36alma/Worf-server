"""add RESTORED to meeting_minutes_history_action_type enum

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-09-19 00:00:01.000000

Egy archivált (ARCHIVED) jegyzőkönyv-verzió tartalmából új DRAFT verzió
készítésének (`POST /v1/minutes/restore`) audit-bejegyzés típusa.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "d0e1f2a3b4c5"
down_revision: Union[str, Sequence[str], None] = "c9d0e1f2a3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE meeting_minutes_history_action_type ADD VALUE IF NOT EXISTS 'RESTORED'")


def downgrade() -> None:
    """Downgrade schema."""
    pass
