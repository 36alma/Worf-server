"""add_forget_password_to_mail_log_enum

Revision ID: 8b1d4990aa8e
Revises: ac44dc49a392
Create Date: 2026-01-14 22:41:41.019558

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8b1d4990aa8e'
down_revision: Union[str, Sequence[str], None] = 'ac44dc49a392'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE mail_log_enum ADD VALUE IF NOT EXISTS 'ForgetPasswordNotifier'")


def downgrade() -> None:
    """Downgrade schema."""
    pass
