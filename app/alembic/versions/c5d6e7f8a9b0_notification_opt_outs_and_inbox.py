"""notification opt-outs (exceptions) and in-app inbox

Revision ID: c5d6e7f8a9b0
Revises: b4c5d6e7f8a9
Create Date: 2026-09-24 00:00:00.000000

- A régi `notification_preferences` tábla eldobása: sehol nem volt használva, és hibás volt (a PK még a
  `user_id`-n maradt, így felhasználónként csak egy sor fért el; a `notification_type_enum` értékei kisbetűsek,
  az SQLAlchemy viszont a tagneveket írná). Vele együtt a `notification_type_enum` típus is megszűnik.
- `notification_opt_outs`: értesítési KIVÉTELEK (alapból minden be van kapcsolva, csak a letiltás tárolódik);
  egyedi (user, típus, csatorna, csoport), a NULL csoport is egyedinek számít (NULLS NOT DISTINCT, PG15+).
- `notification_inbox_items`: alkalmazáson belüli értesítések, titkosított címmel/szöveggel és akció-állapottal.
  Az enumok minden értékükkel már most létrejönnek (Postgres-ben az új enum-érték nem használható ugyanabban a
  tranzakcióban, amelyben hozzáadták).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c5d6e7f8a9b0"
down_revision: Union[str, Sequence[str], None] = "b4c5d6e7f8a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

notification_channel_enum = postgresql.ENUM(
    "MAIL", "PUSH", "TELEGRAM", "INBOX", name="notification_channel", create_type=False)
inbox_action_status_enum = postgresql.ENUM(
    "NONE", "PENDING", "COMPLETED", "EXPIRED", name="inbox_action_status", create_type=False)
legacy_notification_type_enum = postgresql.ENUM(
    "mail", "push", "telegram", name="notification_type_enum", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("DROP TABLE IF EXISTS notification_preferences")
    op.execute("DROP TYPE IF EXISTS notification_type_enum")

    notification_channel_enum.create(bind, checkfirst=True)
    inbox_action_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "notification_opt_outs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("notification_type", sa.String(length=64), nullable=False),
        sa.Column("channel", notification_channel_enum, nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "notification_type", "channel", "group_id",
            name="uq_notification_opt_outs_user_type_channel_group",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index("ix_notification_opt_outs_user_id", "notification_opt_outs", ["user_id"])

    op.create_table(
        "notification_inbox_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("notification_type", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=True),
        sa.Column("entity_type", sa.String(length=32), nullable=True),
        sa.Column("entity_id", sa.UUID(), nullable=True),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("title_enc", sa.Text(), nullable=False),
        sa.Column("body_enc", sa.Text(), nullable=False),
        sa.Column("enc_version", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column("action_kind", sa.String(length=48), nullable=True),
        sa.Column("action_status", inbox_action_status_enum, server_default="NONE", nullable=False),
        sa.Column("action_result", sa.String(length=32), nullable=True),
        sa.Column("dedupe_key", sa.String(length=128), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_notification_inbox_items_user_dedupe"),
    )
    op.create_index(
        "ix_notification_inbox_items_user_created", "notification_inbox_items", ["user_id", "created_at", "id"])
    op.create_index("ix_notification_inbox_items_user_read", "notification_inbox_items", ["user_id", "read_at"])
    op.create_index("ix_notification_inbox_items_group_id", "notification_inbox_items", ["group_id"])
    op.create_index("ix_notification_inbox_items_deleted_at", "notification_inbox_items", ["deleted_at"])


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_index("ix_notification_inbox_items_deleted_at", table_name="notification_inbox_items")
    op.drop_index("ix_notification_inbox_items_group_id", table_name="notification_inbox_items")
    op.drop_index("ix_notification_inbox_items_user_read", table_name="notification_inbox_items")
    op.drop_index("ix_notification_inbox_items_user_created", table_name="notification_inbox_items")
    op.drop_table("notification_inbox_items")
    op.drop_index("ix_notification_opt_outs_user_id", table_name="notification_opt_outs")
    op.drop_table("notification_opt_outs")
    inbox_action_status_enum.drop(bind, checkfirst=True)
    notification_channel_enum.drop(bind, checkfirst=True)

    # A régi (használaton kívüli) tábla visszaállítása az f945559a5255 utáni állapotában.
    legacy_notification_type_enum.create(bind, checkfirst=True)
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=True),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("channel", legacy_notification_type_enum, nullable=False),
        sa.Column("enabled", sa.BOOLEAN(), nullable=False),
        sa.Column("force", sa.BOOLEAN(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
