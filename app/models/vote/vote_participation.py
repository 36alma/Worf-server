import datetime
import uuid

import uuid6
from sqlalchemy import UUID, DateTime, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class VoteParticipation(Base):
    """Ki szavazott már az adott szavazáson (anonim szavazásnál is, a választás nélkül).

    A `(poll_id, user_id)` egyediség a dupla szavazás DB-szintű védelme: a service a szavazatokkal
    (`Vote`) egy tranzakcióban szúrja be, így egy felhasználó szavazásonként egyszer szavazhat.
    """
    __tablename__ = "vote_participations"
    __table_args__ = (
        UniqueConstraint("poll_id", "user_id", name="uq_vote_participations_poll_user"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    poll_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    voted_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, server_default=func.now())
