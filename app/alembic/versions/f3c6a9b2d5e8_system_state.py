"""system state

Revision ID: f3c6a9b2d5e8
Revises: e2b5f8a1c4d7
Create Date: 2027-01-01

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f3c6a9b2d5e8"
down_revision: Union[str, None] = "e2b5f8a1c4d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "system_state",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value", sa.String(255), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("system_state")
