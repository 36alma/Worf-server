"""add folder share tables (per-user and per-group)

Revision ID: 2eeb8ead7e3a
Revises: 6b76eec0dae3
Create Date: 2026-08-30 10:05:00.000000

A mappa-szintű ACL a fájloknál már bevált mintát követi: külön tábla az
egyéni felhasználós és külön a csoportos megosztásnak, granuláris
jogkör-flag-ekkel (can_view/can_download/can_upload/can_edit/can_delete/
can_share) a korábbi egyszerű view/edit boolean pár helyett - lásd a
`files_shares`/`files_group_shares` táblák következő migrációban végzett
átalakítását.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2eeb8ead7e3a"
down_revision: Union[str, Sequence[str], None] = "6b76eec0dae3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _flag_columns() -> list[sa.Column]:
    return [
        sa.Column("can_view", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("can_download", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("can_upload", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_edit", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_delete", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_share", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    ]


def upgrade() -> None:
    op.create_table(
        "folders_shares",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("folder_id", sa.UUID(), nullable=False),
        sa.Column("shared_with_user_id", sa.UUID(), nullable=False),
        sa.Column("shared_by_user_id", sa.UUID(), nullable=False),
        *_flag_columns(),
        sa.Column("shared_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("expiration_date", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["folder_id"], ["folders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shared_with_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shared_by_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("folder_id", "shared_with_user_id", name="uq_folder_user_share"),
    )
    op.create_index("idx_folder_shares_user", "folders_shares", ["shared_with_user_id"])
    op.create_index("idx_folder_shares_folder", "folders_shares", ["folder_id"])

    op.create_table(
        "folders_group_shares",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("folder_id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("shared_by_user_id", sa.UUID(), nullable=False),
        *_flag_columns(),
        sa.Column("shared_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("expiration_date", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["folder_id"], ["folders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shared_by_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("folder_id", "group_id", name="uq_folder_group_share"),
    )
    op.create_index("idx_folder_group_shares_group", "folders_group_shares", ["group_id"])
    op.create_index("idx_folder_group_shares_folder", "folders_group_shares", ["folder_id"])


def downgrade() -> None:
    op.drop_index("idx_folder_group_shares_folder", table_name="folders_group_shares")
    op.drop_index("idx_folder_group_shares_group", table_name="folders_group_shares")
    op.drop_table("folders_group_shares")

    op.drop_index("idx_folder_shares_folder", table_name="folders_shares")
    op.drop_index("idx_folder_shares_user", table_name="folders_shares")
    op.drop_table("folders_shares")
