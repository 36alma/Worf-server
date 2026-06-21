"""Add EmailVerify to mail_log_enum

Revision ID: a4aff82761fd
Revises: f7087c31f82e
Create Date: 2026-01-17 14:17:10.304039

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4aff82761fd'
down_revision: Union[str, Sequence[str], None] = 'f7087c31f82e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add 'EmailVerify' value to mail_log_enum
    op.execute("ALTER TYPE mail_log_enum ADD VALUE IF NOT EXISTS 'EmailVerify'")


def downgrade() -> None:
    """Downgrade schema."""
    # Note: PostgreSQL doesn't support removing enum values directly
    # You would need to recreate the enum type without this value
    # For now, we'll leave it as-is since removing enum values is complex
    pass
