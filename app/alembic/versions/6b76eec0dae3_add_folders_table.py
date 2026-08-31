"""add folders table

Revision ID: 6b76eec0dae3
Revises: 22f60da0c364
Create Date: 2026-08-30 10:00:00.000000

Mappa-hierarchia bevezetése a fájlkezeléshez: a `folders` tábla a `files`
mintáját követi (owner_id/scope/group_id), kiegészítve egy önhivatkozó
`parent_folder_id`-vel a beágyazáshoz. A `files.folder_id` opcionális FK
köti össze a meglévő fájlokat a mappákkal (NULL = gyökérszint, a jelenlegi
viselkedés változatlan marad).

`ondelete="RESTRICT"` mindkét FK-n: a végleges törlés előbb az S3-objektumokat
törli alkalmazás-szinten (FolderService), csak utána a DB-sorokat - egy
DB-szintű CASCADE megkerülné ezt és árva storage-objektumokat hagyna hátra.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6b76eec0dae3"
down_revision: Union[str, Sequence[str], None] = "22f60da0c364"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "folders",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("owner_id", sa.UUID(), nullable=False),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=True),
        sa.Column("parent_folder_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_folder_id"], ["folders.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("scope IN ('private', 'group')", name="chk_folder_scope"),
        sa.CheckConstraint(
            "scope != 'group' OR group_id IS NOT NULL", name="chk_folder_group_scope"),
    )
    op.create_index("idx_folders_owner", "folders", ["owner_id"])
    op.create_index("idx_folders_scope", "folders", ["scope"])
    op.create_index(
        "idx_folders_group", "folders", ["group_id"],
        postgresql_where=sa.text("group_id IS NOT NULL"))
    op.create_index("idx_folders_parent", "folders", ["parent_folder_id"])
    op.create_index(
        "idx_folders_deleted", "folders", ["deleted_at"],
        postgresql_where=sa.text("deleted_at IS NULL"))

    op.add_column("files", sa.Column("folder_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "files_folder_id_fkey", "files", "folders", ["folder_id"], ["id"], ondelete="RESTRICT")
    op.create_index(
        "idx_files_folder", "files", ["folder_id"],
        postgresql_where=sa.text("folder_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("idx_files_folder", table_name="files")
    op.drop_constraint("files_folder_id_fkey", "files", type_="foreignkey")
    op.drop_column("files", "folder_id")

    op.drop_index("idx_folders_deleted", table_name="folders")
    op.drop_index("idx_folders_parent", table_name="folders")
    op.drop_index("idx_folders_group", table_name="folders")
    op.drop_index("idx_folders_scope", table_name="folders")
    op.drop_index("idx_folders_owner", table_name="folders")
    op.drop_table("folders")
