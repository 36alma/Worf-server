"""Mofide Datetime

Revision ID: 0da1099072c3
Revises: 6f790b074a21
Create Date: 2026-01-10 21:10:22.670817

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0da1099072c3'
down_revision: Union[str, Sequence[str], None] = '6f790b074a21'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # PostgreSQL-ben a TIMESTAMP a helyes típus datetime adatokhoz
    op.alter_column('email_verification_tokens', 'expires_at',
                    existing_type=postgresql.TIMESTAMP(),
                    type_=sa.DateTime(),  # Ez TIMESTAMP-re fog lefordulni PostgreSQL-ben
                    existing_nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column('email_verification_tokens', 'expires_at',
                    existing_type=sa.DateTime(),
                    type_=postgresql.TIMESTAMP(),
                    existing_nullable=False)
