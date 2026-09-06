"""add file_stars table and star/unstar audit actions

Revision ID: c4d5e6f7a8b9
Revises: 96e8294a7eb0
Create Date: 2026-08-30 15:00:00.000000

Bevezeti a `file_stars` táblát a Drive-szerű "csillagozott" nézethez -
per-user csillagozás fájlokra és mappákra, ugyanazzal a duplacélú mintával,
mint a `files_audit_logs`-nál (`file_id`/`folder_id`, pontosan az egyik
kitöltve). A `chk_audit_action` CHECK-et kiegészíti a `star`/`unstar`
(fájl) és `folder_star`/`folder_unstar` (mappa) akciókkal.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4d5e6f7a8b9"
down_revision: Union[str, Sequence[str], None] = "96e8294a7eb0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FULL_ACTION_LIST = (
    "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
    "'move', 'copy', "
    "'share', 'share_group', 'revoke_share_group', 'share_user', 'revoke_share_user', "
    "'star', 'unstar', "
    "'folder_create', 'folder_rename', 'folder_move', 'folder_delete', 'folder_restore', "
    "'folder_permanent_delete', 'folder_share_user', 'folder_revoke_share_user', "
    "'folder_share_group', 'folder_revoke_share_group', 'folder_star', 'folder_unstar', "
    "'share_link_create', 'share_link_revoke', 'share_link_access'"
)

_PRE_ACTION_LIST = (
    "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
    "'move', 'copy', "
    "'share', 'share_group', 'revoke_share_group', 'share_user', 'revoke_share_user', "
    "'folder_create', 'folder_rename', 'folder_move', 'folder_delete', 'folder_restore', "
    "'folder_permanent_delete', 'folder_share_user', 'folder_revoke_share_user', "
    "'folder_share_group', 'folder_revoke_share_group', "
    "'share_link_create', 'share_link_revoke', 'share_link_access'"
)


def upgrade() -> None:
    op.create_table(
        "file_stars",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=True),
        sa.Column("folder_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["folder_id"], ["folders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "(file_id IS NOT NULL AND folder_id IS NULL) OR "
            "(file_id IS NULL AND folder_id IS NOT NULL)",
            name="chk_file_star_target",
        ),
    )
    op.create_index(
        "uq_file_star_user_file", "file_stars", ["user_id", "file_id"],
        unique=True, postgresql_where=sa.text("file_id IS NOT NULL"),
    )
    op.create_index(
        "uq_file_star_user_folder", "file_stars", ["user_id", "folder_id"],
        unique=True, postgresql_where=sa.text("folder_id IS NOT NULL"),
    )
    op.create_index("idx_file_stars_user", "file_stars", ["user_id"])

    op.drop_constraint("chk_audit_action", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_action", "files_audit_logs", f"action IN ({_FULL_ACTION_LIST})")


def downgrade() -> None:
    op.drop_constraint("chk_audit_action", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_action", "files_audit_logs", f"action IN ({_PRE_ACTION_LIST})")

    op.drop_index("idx_file_stars_user", table_name="file_stars")
    op.drop_index("uq_file_star_user_folder", table_name="file_stars")
    op.drop_index("uq_file_star_user_file", table_name="file_stars")
    op.drop_table("file_stars")
