import datetime
from schemas.JSON.poll import PollStatus
import uuid

import uuid6
from sqlalchemy import UUID, Boolean, CheckConstraint, DateTime, ForeignKey, SmallInteger, String, UniqueConstraint, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base




class Poll(Base):
    """Csoporton belüli szavazás.

    - Új szavazás `DRAFT`-ként jön létre: az opciókat ilyenkor kell felvenni, szavazni csak `ACTIVE` állapotban
      lehet (ezt a service ellenőrzi).
    - A `status` nem natív Postgres enum, hanem VARCHAR + CHECK: új állapot felvételéhez elég a CHECK-et cserélni,
      nem kell `ALTER TYPE`.
    - `closed_at` a tényleges lezárás ideje; a CHECK miatt pontosan akkor van kitöltve, ha a státusz `CLOSED`.
    - Az `(id, is_anonymous)` egyediség a `votes` összetett FK-jának célja: így a `votes` tábla DB-szinten
      kikényszeríti, hogy anonim szavazásnál ne kerüljön user_id a szavazatba, és szavazatok után az
      `is_anonymous` már nem módosítható.
    """
    __tablename__ = "polls"
    __table_args__ = (
        UniqueConstraint("id", "is_anonymous", name="uq_polls_id_is_anonymous"),
        # max_choices csak többválasztós szavazásnál értelmes; NULL = nincs felső korlát.
        CheckConstraint("max_choices IS NULL OR (allow_multiple AND max_choices >= 1)", name="ck_polls_max_choices"),
        CheckConstraint("(status = 'CLOSED') = (closed_at IS NOT NULL)", name="ck_polls_closed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True)
    # A létrehozó törlésekor a szavazás (és az eredménye) a csoportnál marad.
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    question: Mapped[str] = mapped_column(String(500), nullable=False)
    allow_multiple: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_choices: Mapped[int | None] = mapped_column(SmallInteger, nullable=True, default=None)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    show_results_before_close: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[PollStatus] = mapped_column(
        SqlEnum(PollStatus, name="poll_status", native_enum=False, create_constraint=True, length=10),
        nullable=False, default=PollStatus.DRAFT, index=True)
    closed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True, default=None)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), nullable=False, server_default=func.now())
