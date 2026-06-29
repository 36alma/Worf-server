"""add ON DELETE CASCADE to mail_logs.receiver_id FK

Revision ID: b3d4e5f6a7c8
Revises: b2c3d4e5f6a7
Create Date: 2026-06-17 12:49:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "b3d4e5f6a7c8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("mail_logs_receiver_id_fkey", "mail_logs", type_="foreignkey")
    op.create_foreign_key(
        "mail_logs_receiver_id_fkey",
        "mail_logs",
        "users",
        ["receiver_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("mail_logs_receiver_id_fkey", "mail_logs", type_="foreignkey")
    op.create_foreign_key(
        "mail_logs_receiver_id_fkey",
        "mail_logs",
        "users",
        ["receiver_id"],
        ["id"],
    )
