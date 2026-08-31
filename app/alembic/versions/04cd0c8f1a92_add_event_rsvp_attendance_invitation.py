"""add event rsvp, attendance and invitation tables

Revision ID: 04cd0c8f1a92
Revises: 27edacde0bec
Create Date: 2026-08-26 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "04cd0c8f1a92"
down_revision: Union[str, Sequence[str], None] = "27edacde0bec"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "event_rsvp",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column(
            "responded_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now()),
        sa.Column("modified_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["event_id"], ["group_calendar_event.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.CheckConstraint("status IN ('GOING','NOT_GOING','MAYBE')", name="ck_event_rsvp_status"),
        sa.UniqueConstraint("event_id", "user_id", name="uq_event_rsvp_event_user"),
    )
    op.create_index("ix_event_rsvp_event_id", "event_rsvp", ["event_id"])
    op.create_index("ix_event_rsvp_user_id", "event_rsvp", ["user_id"])

    op.create_table(
        "event_attendance",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("attended", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="MANUAL"),
        sa.Column("marked_by_user_id", sa.UUID(), nullable=False),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now()),
        sa.Column("modified_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["event_id"], ["group_calendar_event.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["marked_by_user_id"], ["users.id"]),
        sa.CheckConstraint("source IN ('MANUAL')", name="ck_event_attendance_source"),
        sa.UniqueConstraint("event_id", "user_id", name="uq_event_attendance_event_user"),
    )
    op.create_index("ix_event_attendance_event_id", "event_attendance", ["event_id"])
    op.create_index("ix_event_attendance_user_id", "event_attendance", ["user_id"])

    op.create_table(
        "event_invitation",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("invited_user_id", sa.UUID(), nullable=False),
        sa.Column("invited_by_user_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False, server_default="PENDING"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now()),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["event_id"], ["group_calendar_event.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "status IN ('PENDING','ACCEPTED','DECLINED')", name="ck_event_invitation_status"),
        sa.UniqueConstraint(
            "event_id", "invited_user_id", name="uq_event_invitation_event_invited_user"),
    )
    op.create_index("ix_event_invitation_event_id", "event_invitation", ["event_id"])
    op.create_index("ix_event_invitation_invited_user_id", "event_invitation", ["invited_user_id"])

    op.create_table(
        "event_attendance_audit",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_attendance_id", sa.UUID(), nullable=False),
        sa.Column("previous_attended", sa.Boolean(), nullable=True),
        sa.Column("new_attended", sa.Boolean(), nullable=False),
        sa.Column("changed_by_user_id", sa.UUID(), nullable=False),
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now()),
        sa.Column("ip", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["event_attendance_id"], ["event_attendance.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["users.id"]),
    )
    op.create_index(
        "ix_event_attendance_audit_event_attendance_id",
        "event_attendance_audit", ["event_attendance_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_event_attendance_audit_event_attendance_id", table_name="event_attendance_audit")
    op.drop_table("event_attendance_audit")

    op.drop_index("ix_event_invitation_invited_user_id", table_name="event_invitation")
    op.drop_index("ix_event_invitation_event_id", table_name="event_invitation")
    op.drop_table("event_invitation")

    op.drop_index("ix_event_attendance_user_id", table_name="event_attendance")
    op.drop_index("ix_event_attendance_event_id", table_name="event_attendance")
    op.drop_table("event_attendance")

    op.drop_index("ix_event_rsvp_user_id", table_name="event_rsvp")
    op.drop_index("ix_event_rsvp_event_id", table_name="event_rsvp")
    op.drop_table("event_rsvp")
