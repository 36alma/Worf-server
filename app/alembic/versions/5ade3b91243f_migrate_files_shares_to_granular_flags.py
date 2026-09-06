"""migrate files_shares to granular capability flags

Revision ID: 5ade3b91243f
Revises: 2eeb8ead7e3a
Create Date: 2026-08-30 10:10:00.000000

A `files_shares` (egyéni felhasználós fájlmegosztás) tábla a mai napig
teljesen befejezetlen funkció volt: a modell és a migrációja léteztek, de
sehol a kódban nem volt hozzá create/revoke/list útvonal - egyetlen sor sem
íródott bele soha. Emiatt biztonságosan, backfill nélkül alakítható át az
egyszerű `view_permission`/`edit_permission` boolean párról a
`folders_shares`-nél már bevezetett granuláris jogkör-flag-készletre, és
egyúttal javítjuk az eredeti migrációból örökölt `expiraon_date` elgépelést
is (`expiration_date`-re).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5ade3b91243f"
down_revision: Union[str, Sequence[str], None] = "2eeb8ead7e3a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("files_shares", "view_permission")
    op.drop_column("files_shares", "edit_permission")

    op.add_column(
        "files_shares",
        sa.Column("can_view", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column(
        "files_shares",
        sa.Column("can_download", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column(
        "files_shares",
        sa.Column("can_upload", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "files_shares",
        sa.Column("can_edit", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "files_shares",
        sa.Column("can_delete", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "files_shares",
        sa.Column("can_share", sa.Boolean(), nullable=False, server_default=sa.text("false")))

    op.alter_column("files_shares", "expiraon_date", new_column_name="expiration_date")


def downgrade() -> None:
    op.alter_column("files_shares", "expiration_date", new_column_name="expiraon_date")

    op.drop_column("files_shares", "can_share")
    op.drop_column("files_shares", "can_delete")
    op.drop_column("files_shares", "can_edit")
    op.drop_column("files_shares", "can_upload")
    op.drop_column("files_shares", "can_download")
    op.drop_column("files_shares", "can_view")

    op.add_column(
        "files_shares",
        sa.Column("view_permission", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column(
        "files_shares",
        sa.Column("edit_permission", sa.Boolean(), nullable=False, server_default=sa.text("false")))
