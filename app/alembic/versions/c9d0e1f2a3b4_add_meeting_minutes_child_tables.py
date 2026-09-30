"""add meeting minutes child tables

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-09-17 00:00:01.000000

Jegyzőkönyv (meeting minutes) modul, 1. fázis folytatása: napirendi pontok,
résztvevők és mellékletek. A napirendi pont szabad szöveges tartalma egyetlen
`content_html` mezőben él (szanitizált rich text, "Word-dokumentum"-szerű
szerkesztés, @mention/`/`parancs chipekkel) - nincs külön strukturált feladat
(action item) tábla, egy feladat létrehozása a napirendi pont szövegébe írt
`/task` paranccsal történik, ami nem hoz létre saját adatbázis-sort itt. A
`meeting_attachment.file_id` a meglévő `files` táblára mutat - a fájlfeltöltés
maga a meglévő Files modul folyamatán megy, itt csak a csatolás jön létre.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9d0e1f2a3b4"
down_revision: Union[str, Sequence[str], None] = "b8c9d0e1f2a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


meeting_participant_role_enum = sa.Enum(
    "ATTENDEE", "CHAIR", "LEADER", "MINUTE_TAKER", "WITNESS",
    name="meeting_participant_role",
)
meeting_participant_approval_status_enum = sa.Enum(
    "PENDING", "APPROVED", "REJECTED", name="meeting_participant_approval_status")


def upgrade() -> None:
    op.create_table(
        "meeting_agenda_item",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("minutes_id", sa.UUID(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content_html", sa.Text(), nullable=True),
        sa.Column("presenter_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["minutes_id"], ["meeting_minutes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["presenter_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_meeting_agenda_item_minutes", "meeting_agenda_item", ["minutes_id"])
    op.create_index("idx_meeting_agenda_item_presenter", "meeting_agenda_item", ["presenter_id"])
    op.create_index(
        "ix_meeting_agenda_item_minutes_sort", "meeting_agenda_item", ["minutes_id", "sort_order"])

    op.create_table(
        "meeting_participant",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("minutes_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("role", meeting_participant_role_enum, nullable=False),
        sa.Column("approval_status", meeting_participant_approval_status_enum, nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["minutes_id"], ["meeting_minutes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "user_id IS NOT NULL OR display_name IS NOT NULL", name="chk_participant_identity"),
    )
    op.create_index("idx_meeting_participant_minutes", "meeting_participant", ["minutes_id"])
    op.create_index("idx_meeting_participant_user", "meeting_participant", ["user_id"])
    op.create_index("idx_meeting_participant_role", "meeting_participant", ["role"])
    op.create_index(
        "ux_meeting_participant_minutes_user", "meeting_participant", ["minutes_id", "user_id"],
        unique=True, postgresql_where=sa.text("user_id IS NOT NULL"))

    op.create_table(
        "meeting_attachment",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("minutes_id", sa.UUID(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=True),
        sa.Column("uploaded_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["minutes_id"], ["meeting_minutes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_meeting_attachment_minutes", "meeting_attachment", ["minutes_id"])
    op.create_index("idx_meeting_attachment_file", "meeting_attachment", ["file_id"])
    op.create_index(
        "ux_meeting_attachment_minutes_file", "meeting_attachment", ["minutes_id", "file_id"],
        unique=True)


def downgrade() -> None:
    op.drop_index("ux_meeting_attachment_minutes_file", table_name="meeting_attachment")
    op.drop_index("idx_meeting_attachment_file", table_name="meeting_attachment")
    op.drop_index("idx_meeting_attachment_minutes", table_name="meeting_attachment")
    op.drop_table("meeting_attachment")

    op.drop_index("ux_meeting_participant_minutes_user", table_name="meeting_participant")
    op.drop_index("idx_meeting_participant_role", table_name="meeting_participant")
    op.drop_index("idx_meeting_participant_user", table_name="meeting_participant")
    op.drop_index("idx_meeting_participant_minutes", table_name="meeting_participant")
    op.drop_table("meeting_participant")

    bind = op.get_bind()
    meeting_participant_approval_status_enum.drop(bind, checkfirst=True)
    meeting_participant_role_enum.drop(bind, checkfirst=True)

    op.drop_index("ix_meeting_agenda_item_minutes_sort", table_name="meeting_agenda_item")
    op.drop_index("idx_meeting_agenda_item_presenter", table_name="meeting_agenda_item")
    op.drop_index("idx_meeting_agenda_item_minutes", table_name="meeting_agenda_item")
    op.drop_table("meeting_agenda_item")
