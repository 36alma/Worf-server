"""votes.isuserdeleted, a votes.user_id FK eltávolítása

Revision ID: b6c7d8e9f0a1
Revises: e7f8a9b0c1d2
Create Date: 2026-10-29 00:00:00.000000

A felhasználó törlésekor a szavazat nem törlődik (korábban ON DELETE CASCADE), hanem a `isuserdeleted`
kerül True-ra. Ehhez a `user_id` nem hivatkozhat FK-val a `users`-re.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b6c7d8e9f0a1"
down_revision: Union[str, Sequence[str], None] = "e7f8a9b0c1d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("votes", sa.Column("isuserdeleted", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.drop_constraint("votes_user_id_fkey", "votes", type_="foreignkey")


def downgrade() -> None:
    op.execute("DELETE FROM votes WHERE isuserdeleted")
    op.create_foreign_key("votes_user_id_fkey", "votes", "users", ["user_id"], ["id"], ondelete="CASCADE")
    op.drop_column("votes", "isuserdeleted")
