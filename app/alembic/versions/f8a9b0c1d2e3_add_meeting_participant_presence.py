"""meeting_participant: jelenlét mértéke/módja, megjegyzés, csoport szerepkör snapshot

Revision ID: f8a9b0c1d2e3
Revises: b6c7d8e9f0a1
Create Date: 2026-11-25 00:00:00.000000

A naptáreseményből felvett (vagy kézzel rögzített) résztvevőknél tároljuk, milyen mértékben
(teljes / részben / távol) és módon (személyesen / online) voltak jelen, egy rövid megjegyzéssel,
valamint a csoportbeli szerepkör nevét a felvétel pillanatában. Minden új oszlop nullable,
a meglévő sorok érintetlenek maradnak.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f8a9b0c1d2e3"
down_revision: Union[str, Sequence[str], None] = "b6c7d8e9f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


meeting_participant_presence_enum = sa.Enum(
    "FULL", "PARTIAL", "ABSENT", name="meeting_participant_presence")
meeting_participant_attendance_mode_enum = sa.Enum(
    "IN_PERSON", "ONLINE", name="meeting_participant_attendance_mode")


def upgrade() -> None:
    bind = op.get_bind()
    meeting_participant_presence_enum.create(bind, checkfirst=True)
    meeting_participant_attendance_mode_enum.create(bind, checkfirst=True)

    op.add_column("meeting_participant", sa.Column("presence", meeting_participant_presence_enum, nullable=True))
    op.add_column(
        "meeting_participant",
        sa.Column("attendance_mode", meeting_participant_attendance_mode_enum, nullable=True),
    )
    op.add_column("meeting_participant", sa.Column("presence_note", sa.String(length=255), nullable=True))
    op.add_column("meeting_participant", sa.Column("group_role_name", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("meeting_participant", "group_role_name")
    op.drop_column("meeting_participant", "presence_note")
    op.drop_column("meeting_participant", "attendance_mode")
    op.drop_column("meeting_participant", "presence")

    bind = op.get_bind()
    meeting_participant_attendance_mode_enum.drop(bind, checkfirst=True)
    meeting_participant_presence_enum.drop(bind, checkfirst=True)
