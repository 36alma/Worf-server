"""add minutes tags, user archive and soft delete

Revision ID: b4c5d6e7f8a9
Revises: a3b4c5d6e7f8
Create Date: 2026-09-20 00:00:01.000000

- `meeting_minutes.archived_at/archived_by_id`: felhasználói archiválás (nem az ARCHIVED státusz!)
- `meeting_minutes.deleted_at/deleted_by_id`: soft delete (kuka, `MINUTES_TRASH_RETENTION_DAYS` napig visszaállítható)
- `meeting_minutes_tag`: szabad szöveges címkék jegyzőkönyvenként
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4c5d6e7f8a9"
down_revision: Union[str, Sequence[str], None] = "a3b4c5d6e7f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("meeting_minutes", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("meeting_minutes", sa.Column("archived_by_id", sa.UUID(), nullable=True))
    op.add_column("meeting_minutes", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("meeting_minutes", sa.Column("deleted_by_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_meeting_minutes_archived_by_id_users", "meeting_minutes", "users",
        ["archived_by_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key(
        "fk_meeting_minutes_deleted_by_id_users", "meeting_minutes", "users",
        ["deleted_by_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_meeting_minutes_archived_at", "meeting_minutes", ["archived_at"])
    op.create_index("ix_meeting_minutes_deleted_at", "meeting_minutes", ["deleted_at"])

    op.create_table(
        "meeting_minutes_tag",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("minutes_id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("name_key", sa.String(length=50), nullable=False),
        sa.Column("created_by_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["minutes_id"], ["meeting_minutes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_meeting_minutes_tag_minutes_id", "meeting_minutes_tag", ["minutes_id"])
    op.create_index(
        "ux_meeting_minutes_tag_minutes_key", "meeting_minutes_tag", ["minutes_id", "name_key"], unique=True)
    op.create_index("ix_meeting_minutes_tag_group_key", "meeting_minutes_tag", ["group_id", "name_key"])


def downgrade() -> None:
    op.drop_index("ix_meeting_minutes_tag_group_key", table_name="meeting_minutes_tag")
    op.drop_index("ux_meeting_minutes_tag_minutes_key", table_name="meeting_minutes_tag")
    op.drop_index("ix_meeting_minutes_tag_minutes_id", table_name="meeting_minutes_tag")
    op.drop_table("meeting_minutes_tag")

    op.drop_index("ix_meeting_minutes_deleted_at", table_name="meeting_minutes")
    op.drop_index("ix_meeting_minutes_archived_at", table_name="meeting_minutes")
    op.drop_constraint("fk_meeting_minutes_deleted_by_id_users", "meeting_minutes", type_="foreignkey")
    op.drop_constraint("fk_meeting_minutes_archived_by_id_users", "meeting_minutes", type_="foreignkey")
    op.drop_column("meeting_minutes", "deleted_by_id")
    op.drop_column("meeting_minutes", "deleted_at")
    op.drop_column("meeting_minutes", "archived_by_id")
    op.drop_column("meeting_minutes", "archived_at")
