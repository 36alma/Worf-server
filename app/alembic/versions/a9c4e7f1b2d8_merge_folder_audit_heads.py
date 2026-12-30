"""merge heads

Revision ID: a9c4e7f1b2d8
Revises: f3a8b5c02d46, b7d1e94a3c58
Create Date: 2026-12-30 22:00:00.000000

A mappamásolás és a törlés-naplózás javítása ugyanarra a revízióra épült. A két
CHECK constraint független egymástól, ezért elég összefésülni az ágakat.
"""
from typing import Sequence, Union


revision: str = "a9c4e7f1b2d8"
down_revision: Union[str, Sequence[str], None] = ("f3a8b5c02d46", "b7d1e94a3c58")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
