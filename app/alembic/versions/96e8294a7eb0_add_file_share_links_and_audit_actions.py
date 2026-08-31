"""add file_share_links table and rename/move/copy/share-link audit actions

Revision ID: 96e8294a7eb0
Revises: 4c9e21f7a8b1
Create Date: 2026-08-30 14:00:00.000000

Nyilvános, hitelesítés nélkül elérhető fájl-megosztási linkeket vezet be
(`file_share_links`), opcionális lejárattal és opcionális jelszavas
védelemmel. A token két részre bomlik: `lookup_id` (plaintext, indexelt,
csak keresésre) + `token_hash` (a titok Argon2-hashe) - a hashelt titkot
nem lehet közvetlenül WHERE-ben keresni, ezért kell a külön lookup mező,
ugyanúgy, mint az access tokeneknél a JTI + hashelt token pár.

A `chk_audit_action` CHECK-et kiegészíti a fájl-szintű `move`/`copy`
műveletekkel (eddig csak a mappáknak volt `folder_move` megfelelőjük) és a
share-link akciókkal (`share_link_create`, `share_link_revoke`,
`share_link_access`).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "96e8294a7eb0"
down_revision: Union[str, Sequence[str], None] = "4c9e21f7a8b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FULL_ACTION_LIST = (
    "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
    "'move', 'copy', "
    "'share', 'share_group', 'revoke_share_group', 'share_user', 'revoke_share_user', "
    "'folder_create', 'folder_rename', 'folder_move', 'folder_delete', 'folder_restore', "
    "'folder_permanent_delete', 'folder_share_user', 'folder_revoke_share_user', "
    "'folder_share_group', 'folder_revoke_share_group', "
    "'share_link_create', 'share_link_revoke', 'share_link_access'"
)

_PRE_ACTION_LIST = (
    "'upload', 'download', 'delete', 'restore', 'permanent_delete', 'modify', 'rename', "
    "'share', 'share_group', 'revoke_share_group', 'share_user', 'revoke_share_user', "
    "'folder_create', 'folder_rename', 'folder_move', 'folder_delete', 'folder_restore', "
    "'folder_permanent_delete', 'folder_share_user', 'folder_revoke_share_user', "
    "'folder_share_group', 'folder_revoke_share_group'"
)


def upgrade() -> None:
    op.create_table(
        "file_share_links",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("created_by_user_id", sa.UUID(), nullable=False),
        sa.Column("lookup_id", sa.String(length=64), nullable=False),
        sa.Column("token_hash", sa.TEXT(), nullable=False),
        sa.Column("permission", sa.TEXT(), nullable=False),
        sa.Column("password_hash", sa.TEXT(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("last_accessed_at", sa.DateTime(), nullable=True),
        sa.Column("access_count", sa.BIGINT(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lookup_id", name="uq_file_share_links_lookup_id"),
        sa.CheckConstraint(
            "permission IN ('view', 'download')", name="chk_share_link_permission"),
    )
    op.create_index("idx_file_share_links_file_id", "file_share_links", ["file_id"])
    op.create_index(
        "idx_file_share_links_active", "file_share_links", ["revoked_at"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.drop_constraint("chk_audit_action", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_action", "files_audit_logs", f"action IN ({_FULL_ACTION_LIST})")


def downgrade() -> None:
    op.drop_constraint("chk_audit_action", "files_audit_logs", type_="check")
    op.create_check_constraint(
        "chk_audit_action", "files_audit_logs", f"action IN ({_PRE_ACTION_LIST})")

    op.drop_index("idx_file_share_links_active", table_name="file_share_links")
    op.drop_index("idx_file_share_links_file_id", table_name="file_share_links")
    op.drop_table("file_share_links")
