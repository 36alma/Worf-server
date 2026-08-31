"""add thumbnail/preview fields to files

Revision ID: 4c9e21f7a8b1
Revises: 78644891971e
Create Date: 2026-08-30 12:00:00.000000

Kép-feltöltésekhez tartozó thumbnail/preview generálás állapotát és
útvonalait tároljuk a `files` táblán: `thumbnail_status` (none/pending/
ready/failed), `thumbnail_path`, `preview_path`, valamint a kép
felbontása (`width`/`height`).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4c9e21f7a8b1"
down_revision: Union[str, Sequence[str], None] = "78644891971e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "files",
        sa.Column(
            "thumbnail_status",
            sa.TEXT(),
            nullable=False,
            server_default="none",
        ),
    )
    op.add_column("files", sa.Column("thumbnail_path", sa.TEXT(), nullable=True))
    op.add_column("files", sa.Column("preview_path", sa.TEXT(), nullable=True))
    op.add_column("files", sa.Column("width", sa.INTEGER(), nullable=True))
    op.add_column("files", sa.Column("height", sa.INTEGER(), nullable=True))
    op.create_check_constraint(
        "chk_thumbnail_status",
        "files",
        "thumbnail_status IN ('none', 'pending', 'ready', 'failed')",
    )


def downgrade() -> None:
    op.drop_constraint("chk_thumbnail_status", "files", type_="check")
    op.drop_column("files", "height")
    op.drop_column("files", "width")
    op.drop_column("files", "preview_path")
    op.drop_column("files", "thumbnail_path")
    op.drop_column("files", "thumbnail_status")
