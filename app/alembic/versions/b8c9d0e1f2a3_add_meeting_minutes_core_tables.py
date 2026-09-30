"""add meeting minutes core tables

Revision ID: b8c9d0e1f2a3
Revises: a4f5b6c7d8e9
Create Date: 2026-09-17 00:00:00.000000

Jegyzőkönyv (meeting minutes) modul, 1. fázis: a fejléc tábla
(`meeting_minutes`) és a hozzá tartozó audit-history tábla
(`meeting_minutes_history`, a `task_history` mintájára). A gyerektáblák
(napirendi pont, feladat, résztvevő, melléklet) a következő migrációban
jönnek létre, mert azok FK-znak erre a táblára.

A `meeting_minutes_status` enumot már itt a teljes (4 értékű) alakjában
hozzuk létre, annak ellenére, hogy a finalize/approve/reject átmenetek csak
egy későbbi fázisban kerülnek bekötésre - Postgres-ben `ALTER TYPE ... ADD
VALUE` nem futtatható ugyanabban a tranzakcióban, ahol hivatkozzák rá, így
egy törékeny későbbi enum-migrációt spórolunk meg.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8c9d0e1f2a3"
down_revision: Union[str, Sequence[str], None] = "a4f5b6c7d8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


meeting_minutes_status_enum = sa.Enum(
    "DRAFT", "PENDING_APPROVAL", "APPROVED", "ARCHIVED", name="meeting_minutes_status")


def upgrade() -> None:
    op.create_table(
        "meeting_minutes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("root_minutes_id", sa.UUID(), nullable=True),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("calendar_event_id", sa.UUID(), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("meeting_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("minute_taker_id", sa.UUID(), nullable=True),
        sa.Column(
            "status",
            meeting_minutes_status_enum,
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["root_minutes_id"], ["meeting_minutes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["calendar_event_id"], ["group_calendar_event.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["minute_taker_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_meeting_minutes_root", "meeting_minutes", ["root_minutes_id"])
    op.create_index("idx_meeting_minutes_group", "meeting_minutes", ["group_id"])
    op.create_index(
        "idx_meeting_minutes_calendar_event", "meeting_minutes", ["calendar_event_id"],
        postgresql_where=sa.text("calendar_event_id IS NOT NULL"))
    op.create_index("idx_meeting_minutes_minute_taker", "meeting_minutes", ["minute_taker_id"])
    op.create_index("idx_meeting_minutes_status", "meeting_minutes", ["status"])
    op.create_index("idx_meeting_minutes_meeting_date", "meeting_minutes", ["meeting_date"])

    op.create_table(
        "meeting_minutes_history",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("minutes_id", sa.UUID(), nullable=True),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column(
            "action_type",
            sa.Enum(
                "CREATED", "FIELD_CHANGED", "AGENDA_ITEM_ADDED", "AGENDA_ITEM_MODIFIED",
                "AGENDA_ITEM_REMOVED", "PARTICIPANT_ADDED", "PARTICIPANT_MODIFIED",
                "PARTICIPANT_REMOVED", "ATTACHMENT_ADDED", "ATTACHMENT_REMOVED", "FINALIZED",
                "WITNESS_APPROVED", "WITNESS_REJECTED", "APPROVED", "ARCHIVED_FOR_REVISION",
                "REVISED", "DELETED",
                name="meeting_minutes_history_action_type",
            ),
            nullable=False,
        ),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["minutes_id"], ["meeting_minutes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_meeting_minutes_history_minutes", "meeting_minutes_history", ["minutes_id"])
    op.create_index("idx_meeting_minutes_history_group", "meeting_minutes_history", ["group_id"])
    op.create_index("idx_meeting_minutes_history_user", "meeting_minutes_history", ["user_id"])
    op.create_index(
        "idx_meeting_minutes_history_action_type", "meeting_minutes_history", ["action_type"])
    op.create_index(
        "idx_meeting_minutes_history_created_at", "meeting_minutes_history", ["created_at"])


def downgrade() -> None:
    op.drop_index("idx_meeting_minutes_history_created_at", table_name="meeting_minutes_history")
    op.drop_index("idx_meeting_minutes_history_action_type", table_name="meeting_minutes_history")
    op.drop_index("idx_meeting_minutes_history_user", table_name="meeting_minutes_history")
    op.drop_index("idx_meeting_minutes_history_group", table_name="meeting_minutes_history")
    op.drop_index("idx_meeting_minutes_history_minutes", table_name="meeting_minutes_history")
    op.drop_table("meeting_minutes_history")
    sa.Enum(name="meeting_minutes_history_action_type").drop(op.get_bind(), checkfirst=True)

    op.drop_index("idx_meeting_minutes_meeting_date", table_name="meeting_minutes")
    op.drop_index("idx_meeting_minutes_status", table_name="meeting_minutes")
    op.drop_index("idx_meeting_minutes_minute_taker", table_name="meeting_minutes")
    op.drop_index("idx_meeting_minutes_calendar_event", table_name="meeting_minutes")
    op.drop_index("idx_meeting_minutes_group", table_name="meeting_minutes")
    op.drop_index("idx_meeting_minutes_root", table_name="meeting_minutes")
    op.drop_table("meeting_minutes")

    bind = op.get_bind()
    meeting_minutes_status_enum.drop(bind, checkfirst=True)
