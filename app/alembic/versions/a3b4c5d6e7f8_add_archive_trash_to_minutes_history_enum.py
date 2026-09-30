"""add ARCHIVED/UNARCHIVED/UNDELETED/PURGED to meeting_minutes_history_action_type enum

Revision ID: a3b4c5d6e7f8
Revises: f2a3b4c5d6e7
Create Date: 2026-09-20 00:00:00.000000

A jegyzőkönyv felhasználói archiválásának (`/archive`, `/unarchive`), a kukából
való visszaállításnak (`/trash/restore`) és a 30 nap utáni végleges törlésnek
(takarító) audit-bejegyzés típusai. Külön migráció, mert Postgres-ben az
`ALTER TYPE ... ADD VALUE` értékére ugyanabban a tranzakcióban nem lehet hivatkozni.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "a3b4c5d6e7f8"
down_revision: Union[str, Sequence[str], None] = "f2a3b4c5d6e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    for value in ("ARCHIVED", "UNARCHIVED", "UNDELETED", "PURGED"):
        op.execute(f"ALTER TYPE meeting_minutes_history_action_type ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    """Downgrade schema."""
    pass
