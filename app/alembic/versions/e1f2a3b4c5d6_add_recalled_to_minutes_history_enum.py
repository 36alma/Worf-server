"""add RECALLED to meeting_minutes_history_action_type enum

Revision ID: e1f2a3b4c5d6
Revises: d0e1f2a3b4c5
Create Date: 2026-09-19 00:00:02.000000

A hitelesítésre küldött (PENDING_APPROVAL) jegyzőkönyv lezárásának visszavonása
(`POST /v1/minutes/recall`) audit-bejegyzés típusa.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, Sequence[str], None] = "d0e1f2a3b4c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE meeting_minutes_history_action_type ADD VALUE IF NOT EXISTS 'RECALLED'")


def downgrade() -> None:
    """Downgrade schema."""
    pass
