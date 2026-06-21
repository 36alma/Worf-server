"""Devices table last_authentication change column types

Revision ID: 52fe8754fea2
Revises: 90d98e6427b4
Create Date: 2026-01-10 20:38:29.151828

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '52fe8754fea2'
down_revision: Union[str, Sequence[str], None] = '90d98e6427b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # PostgreSQL-ben TIMESTAMP a helyes típus (nincs DATETIME)
    op.alter_column('devices', 'last_authentication',
                    existing_type=postgresql.TIMESTAMP(),
                    type_=postgresql.TIMESTAMP(),
                    existing_nullable=False)
    op.alter_column('email_verification_tokens', 'expires_at',
                    existing_type=postgresql.TIMESTAMP(),
                    type_=postgresql.TIMESTAMP(),
                    existing_nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column('email_verification_tokens', 'expires_at',
                    existing_type=postgresql.TIMESTAMP(),
                    type_=postgresql.TIMESTAMP(),
                    existing_nullable=False)
    op.alter_column('devices', 'last_authentication',
                    existing_type=postgresql.TIMESTAMP(),
                    type_=postgresql.TIMESTAMP(),
                    existing_nullable=False)
