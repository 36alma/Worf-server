"""polls, poll options, votes, vote participations and vote tokens

Revision ID: e7f8a9b0c1d2
Revises: d6e7f8a9b0c1
Create Date: 2026-10-17 00:00:00.000000

- `polls`: csoporton belüli szavazás. A státusz VARCHAR + CHECK (nem natív enum, így új állapothoz nem kell
  `ALTER TYPE`); `closed_at` pontosan akkor kitöltött, ha a státusz CLOSED.
- `poll_options`: opciók, szavazáson belül egyedi pozícióval.
- `vote_participations`: ki szavazott már (anonim szavazásnál is) - `(poll_id, user_id)` egyedi, ez véd a dupla
  szavazás ellen.
- `votes`: a választások; anonim szavazásnál `user_id` nélkül, időbélyeg nélkül, uuid4 azonosítóval. Két összetett
  FK: `(poll_id, is_anonymous)` -> `polls` (az anonimitás DB-szinten kikényszerítve, szavazatok után nem
  állítható át) és `(option_id, poll_id)` -> `poll_options` (csak a saját szavazás opciójára mutathat).
- `vote_tokens`: szavazásra és felhasználóra kiadott, lejáró, egyszer használható token (`lookup_id` + Argon2 hash).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e7f8a9b0c1d2"
down_revision: Union[str, Sequence[str], None] = "d6e7f8a9b0c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "polls",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("question", sa.String(length=500), nullable=False),
        sa.Column("allow_multiple", sa.Boolean(), nullable=False),
        sa.Column("max_choices", sa.SmallInteger(), nullable=True),
        sa.Column("is_anonymous", sa.Boolean(), nullable=False),
        sa.Column("show_results_before_close", sa.Boolean(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("DRAFT", "ACTIVE", "CLOSED", name="poll_status", native_enum=False,
                    create_constraint=True, length=10),
            nullable=False,
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "is_anonymous", name="uq_polls_id_is_anonymous"),
        sa.CheckConstraint(
            "max_choices IS NULL OR (allow_multiple AND max_choices >= 1)", name="ck_polls_max_choices"),
        sa.CheckConstraint("(status = 'CLOSED') = (closed_at IS NOT NULL)", name="ck_polls_closed_at"),
    )
    op.create_index("ix_polls_group_id", "polls", ["group_id"])
    op.create_index("ix_polls_status", "polls", ["status"])

    op.create_table(
        "poll_options",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("poll_id", sa.UUID(), nullable=False),
        sa.Column("text", sa.String(length=255), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["poll_id"], ["polls.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("poll_id", "position", name="uq_poll_options_poll_position"),
        sa.UniqueConstraint("id", "poll_id", name="uq_poll_options_id_poll"),
    )

    op.create_table(
        "vote_participations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("poll_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("voted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["poll_id"], ["polls.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("poll_id", "user_id", name="uq_vote_participations_poll_user"),
    )
    op.create_index("ix_vote_participations_user_id", "vote_participations", ["user_id"])

    op.create_table(
        "votes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("poll_id", sa.UUID(), nullable=False),
        sa.Column("option_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("is_anonymous", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["poll_id", "is_anonymous"], ["polls.id", "polls.is_anonymous"],
            ondelete="CASCADE", name="fk_votes_poll_anonymity"),
        sa.ForeignKeyConstraint(
            ["option_id", "poll_id"], ["poll_options.id", "poll_options.poll_id"],
            name="fk_votes_option_poll"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("is_anonymous = (user_id IS NULL)", name="ck_votes_anonymity"),
        sa.UniqueConstraint("poll_id", "user_id", "option_id", name="uq_votes_poll_user_option"),
    )
    op.create_index("ix_votes_poll_option", "votes", ["poll_id", "option_id"])
    op.create_index("ix_votes_user_id", "votes", ["user_id"])

    op.create_table(
        "vote_tokens",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("poll_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("lookup_id", sa.String(length=64), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["poll_id"], ["polls.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lookup_id"),
    )
    op.create_index("ix_vote_tokens_poll_id", "vote_tokens", ["poll_id"])
    op.create_index("ix_vote_tokens_user_id", "vote_tokens", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_vote_tokens_user_id", table_name="vote_tokens")
    op.drop_index("ix_vote_tokens_poll_id", table_name="vote_tokens")
    op.drop_table("vote_tokens")
    op.drop_index("ix_votes_user_id", table_name="votes")
    op.drop_index("ix_votes_poll_option", table_name="votes")
    op.drop_table("votes")
    op.drop_index("ix_vote_participations_user_id", table_name="vote_participations")
    op.drop_table("vote_participations")
    op.drop_table("poll_options")
    op.drop_index("ix_polls_status", table_name="polls")
    op.drop_index("ix_polls_group_id", table_name="polls")
    op.drop_table("polls")
