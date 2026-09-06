"""migrate files_group_shares to granular capability flags

Revision ID: 91f762d8cb4b
Revises: 5ade3b91243f
Create Date: 2026-08-30 10:15:00.000000

A `files_group_shares` táblának - a `files_shares`-sel ellentétben - VAN élő
adata (ez a jelenleg egyetlen ténylegesen működő megosztási út), ezért itt
valódi backfill kell: az új oszlopokat felvesszük, a régi `view_permission`/
`edit_permission` értékekből átmásoljuk (`can_view`/`can_download` <-
`view_permission`, `can_edit`/`can_upload` <- `edit_permission`), az új
`can_delete`/`can_share` képességeket pedig alapból KIKAPCSOLVA hagyjuk minden
meglévő soron - senki nem kap csendben új, destruktív/delegáló jogot.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "91f762d8cb4b"
down_revision: Union[str, Sequence[str], None] = "5ade3b91243f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "files_group_shares",
        sa.Column("can_view", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "files_group_shares",
        sa.Column("can_download", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "files_group_shares",
        sa.Column("can_upload", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "files_group_shares",
        sa.Column("can_edit", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "files_group_shares",
        sa.Column("can_delete", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "files_group_shares",
        sa.Column("can_share", sa.Boolean(), nullable=False, server_default=sa.text("false")))

    op.execute(
        "UPDATE files_group_shares SET "
        "can_view = view_permission, "
        "can_download = view_permission, "
        "can_edit = edit_permission, "
        "can_upload = edit_permission"
    )

    # Jövőbeli beszúrásoknál a view/download alapból bekapcsolt legyen,
    # ahogy a régi view_permission=True is alapértelmezett volt.
    op.alter_column("files_group_shares", "can_view", server_default=sa.text("true"))
    op.alter_column("files_group_shares", "can_download", server_default=sa.text("true"))

    op.drop_column("files_group_shares", "view_permission")
    op.drop_column("files_group_shares", "edit_permission")


def downgrade() -> None:
    op.add_column(
        "files_group_shares",
        sa.Column("view_permission", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column(
        "files_group_shares",
        sa.Column("edit_permission", sa.Boolean(), nullable=False, server_default=sa.text("false")))

    op.execute(
        "UPDATE files_group_shares SET "
        "view_permission = can_view, "
        "edit_permission = can_edit"
    )

    op.drop_column("files_group_shares", "can_share")
    op.drop_column("files_group_shares", "can_delete")
    op.drop_column("files_group_shares", "can_edit")
    op.drop_column("files_group_shares", "can_upload")
    op.drop_column("files_group_shares", "can_download")
    op.drop_column("files_group_shares", "can_view")
