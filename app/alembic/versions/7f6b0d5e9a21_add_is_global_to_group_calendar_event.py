"""add is_global to group calendar event

Revision ID: 7f6b0d5e9a21
Revises: 397f7a234c8b
Create Date: 2026-02-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "7f6b0d5e9a21"
down_revision: Union[str, Sequence[str], None] = "397f7a234c8b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_calendar_event",
        sa.Column("is_global", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.alter_column("group_calendar_event", "is_global", server_default=None)


def downgrade() -> None:
    op.drop_column("group_calendar_event", "is_global")
