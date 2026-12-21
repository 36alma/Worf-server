import uuid

import uuid6
from sqlalchemy import UUID, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class PollOption(Base):
    """Egy szavazás választható opciója.

    - A `(poll_id, position)` egyedi, és SQLite miatt nem DEFERRABLE: átrendezéskor a service előbb ideiglenes
      (pl. negatív) pozíciókra tegye az érintett sorokat, és csak utána a véglegesekre.
    - Az `(id, poll_id)` egyediség a `votes` összetett FK-jának célja, így szavazat csak a saját szavazásának
      opciójára mutathat.
    - Szavazatot kapott opció nem törölhető (a `votes` FK-ja NO ACTION), a szavazás törlése viszont mindent visz.
    """
    __tablename__ = "poll_options"
    __table_args__ = (
        UniqueConstraint("poll_id", "position", name="uq_poll_options_poll_position"),
        UniqueConstraint("id", "poll_id", name="uq_poll_options_id_poll"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    poll_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("polls.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
