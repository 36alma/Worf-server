"""séma és modellek összehangolása

Revision ID: c4d81f6a2e97
Revises: 1a097db653f3
Create Date: 2026-12-28 23:55:00.000000

A migrációk és a modellek eltértek, ezért minden új `--autogenerate` tele volt idegen változással. Az indexeket
átnevezzük (nem építjük újra), a hiányzó kettőt létrehozzuk, és eldobjuk a `telegram_link_tokens` táblát: ezt a kód
rég nem használja, a helyére a `telegramlinktoken` lépett. Az `alembic check` innentől nem találhat eltérést.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c4d81f6a2e97"
down_revision: Union[str, Sequence[str], None] = "1a097db653f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RENAMED_INDEXES: dict[str, str] = {
    "idx_meeting_agenda_item_minutes": "ix_meeting_agenda_item_minutes_id",
    "idx_meeting_agenda_item_presenter": "ix_meeting_agenda_item_presenter_id",
    "idx_meeting_attachment_file": "ix_meeting_attachment_file_id",
    "idx_meeting_attachment_minutes": "ix_meeting_attachment_minutes_id",
    "idx_meeting_minutes_calendar_event": "ix_meeting_minutes_calendar_event_id",
    "idx_meeting_minutes_group": "ix_meeting_minutes_group_id",
    "idx_meeting_minutes_meeting_date": "ix_meeting_minutes_meeting_date",
    "idx_meeting_minutes_minute_taker": "ix_meeting_minutes_minute_taker_id",
    "idx_meeting_minutes_root": "ix_meeting_minutes_root_minutes_id",
    "idx_meeting_minutes_status": "ix_meeting_minutes_status",
    "idx_meeting_minutes_history_action_type": "ix_meeting_minutes_history_action_type",
    "idx_meeting_minutes_history_created_at": "ix_meeting_minutes_history_created_at",
    "idx_meeting_minutes_history_group": "ix_meeting_minutes_history_group_id",
    "idx_meeting_minutes_history_minutes": "ix_meeting_minutes_history_minutes_id",
    "idx_meeting_minutes_history_user": "ix_meeting_minutes_history_user_id",
    "idx_meeting_participant_minutes": "ix_meeting_participant_minutes_id",
    "idx_meeting_participant_role": "ix_meeting_participant_role",
    "idx_meeting_participant_user": "ix_meeting_participant_user_id",
}


def upgrade() -> None:
    for old, new in RENAMED_INDEXES.items():
        op.execute(f"ALTER INDEX {old} RENAME TO {new}")
    op.create_index("ix_meeting_attachment_uploaded_by_user_id", "meeting_attachment", ["uploaded_by_user_id"])
    op.create_index("ix_oauth_refresh_tokens_client_id", "oauth_refresh_tokens", ["client_id"])
    op.execute("UPDATE files SET mime_type = 'application/octet-stream' WHERE mime_type IS NULL")
    op.alter_column("files", "mime_type", existing_type=sa.TEXT(), nullable=False)
    op.drop_table("telegram_link_tokens")


def downgrade() -> None:
    op.create_table(
        "telegram_link_tokens",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("token", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_telegram_link_tokens_id", "telegram_link_tokens", ["id"])
    op.create_index("ix_telegram_link_tokens_token", "telegram_link_tokens", ["token"])
    op.alter_column("files", "mime_type", existing_type=sa.TEXT(), nullable=True)
    op.drop_index("ix_oauth_refresh_tokens_client_id", table_name="oauth_refresh_tokens")
    op.drop_index("ix_meeting_attachment_uploaded_by_user_id", table_name="meeting_attachment")
    for old, new in RENAMED_INDEXES.items():
        op.execute(f"ALTER INDEX {new} RENAME TO {old}")
