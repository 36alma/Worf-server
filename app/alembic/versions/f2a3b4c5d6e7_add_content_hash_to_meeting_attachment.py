"""add content_hash to meeting_attachment

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-09-19 00:00:03.000000

Az idempotens PDF-exporthoz (`POST /v1/minutes/export/pdf`): az exportált PDF melléklet a renderelt
HTML SHA-256 lenyomatát tárolja, így azonos tartalomra a szerver nem hoz létre új fájlt, hanem a
meglévőt adja vissza. Nullable és backfill nélküli: a régi exportok egyszerűen sosem találnak.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a3b4c5d6e7"
down_revision: Union[str, Sequence[str], None] = "e1f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("meeting_attachment", sa.Column("content_hash", sa.String(length=64), nullable=True))
    op.create_index(
        "ix_meeting_attachment_minutes_content_hash", "meeting_attachment", ["minutes_id", "content_hash"])


def downgrade() -> None:
    op.drop_index("ix_meeting_attachment_minutes_content_hash", table_name="meeting_attachment")
    op.drop_column("meeting_attachment", "content_hash")
