"""add jwks column to oauth_clients (private_key_jwt client auth)

Revision ID: 9b2f5e6a1c3d
Revises: 05456f53ad29
Create Date: 2026-08-28 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9b2f5e6a1c3d"
down_revision: Union[str, Sequence[str], None] = "05456f53ad29"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns("oauth_clients")}

    if "jwks" not in columns:
        op.add_column("oauth_clients", sa.Column("jwks", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c["name"] for c in inspector.get_columns("oauth_clients")}

    if "jwks" in columns:
        op.drop_column("oauth_clients", "jwks")
