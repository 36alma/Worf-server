import datetime
import uuid

from sqlalchemy import UUID, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from uuid6 import uuid7

from db.base import Base


class VoteToken(Base):
    """Egy adott szavazásra, egy adott felhasználónak kiadott, egyszer használható szavazó token.

    - A token két részből áll, ugyanúgy, mint a `FileShareLink`-nél: `lookup_id` (plaintext, csak keresésre) +
      a titok Argon2-hashe a `token_hash`-ben. Az Argon2 véletlen sóval dolgozik, ezért a hash-re közvetlenül
      nem lehet WHERE-ben keresni.
    - Az állapotot csak az időbélyegek hordozzák (`used_at`, `revoked_at`), nincs mellettük külön bool, ami
      elcsúszhatna tőlük.
    - Felhasználás csak atomikusan: a titok ellenőrzése után
      `UPDATE vote_tokens SET used_at = now() WHERE id = :id AND used_at IS NULL AND revoked_at IS NULL
      AND expires_at > now() RETURNING id`; ha nem jön vissza sor, a token már nem érvényes. Így két
      párhuzamos kérésből csak az egyik használhatja fel.
    """
    __tablename__ = "vote_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)
    poll_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lookup_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    used_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True, default=None)
    revoked_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, server_default=func.now())
