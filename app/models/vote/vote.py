import uuid

from sqlalchemy import UUID, Boolean, CheckConstraint, ForeignKeyConstraint, Index, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Vote(Base):
    """Egy leadott választás (opciónként egy sor).

    Anonimitás:
    - Anonim szavazásnál a `user_id` NULL, nevesítettnél kötelező. Ezt a CHECK kényszeríti ki, az
      `is_anonymous` értékét pedig az összetett FK a szavazáséhoz köti, így a szavazás anonimitása szavazatok
      után már nem állítható át.
    - Szándékosan nincs időbélyeg, és az id uuid4 (nem uuid7, ami ms-os időt hordoz), hogy a sor ne legyen
      időben összepárosítható a `vote_participations.voted_at`-tel / `vote_tokens.used_at`-tel.
    - Ez alkalmazás-szintű anonimitás (API, exportok, egyszerű DB-olvasás): DB-superuser hozzáféréssel a
      tranzakció-azonosító (xmin) és a WAL alapján a sorok továbbra is összepárosíthatók.

    Dupla szavazás ellen a `VoteParticipation` `(poll_id, user_id)` egyedisége véd: a service ugyanabban a
    tranzakcióban írja a részvételt és a szavazatokat, így párhuzamos kérésből csak az egyik mehet át. Az
    opciók számát (egyválasztósnál 1, különben legfeljebb `max_choices`) és az ismétlődő opciókat a service
    ellenőrzi.
    """
    __tablename__ = "votes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["poll_id", "is_anonymous"], ["polls.id", "polls.is_anonymous"],
            ondelete="CASCADE", name="fk_votes_poll_anonymity"),
        # Nincs ondelete (NO ACTION): szavazatot kapott opció nem törölhető, a szavazás törlésekor viszont a
        # kaszkád a szavazatokat is viszi, így az utasítás végi ellenőrzés már nem talál hivatkozó sort.
        ForeignKeyConstraint(
            ["option_id", "poll_id"], ["poll_options.id", "poll_options.poll_id"],
            name="fk_votes_option_poll"),
        CheckConstraint("is_anonymous = (user_id IS NULL)", name="ck_votes_anonymity"),
        UniqueConstraint("poll_id", "user_id", "option_id", name="uq_votes_poll_user_option"),
        Index("ix_votes_poll_option", "poll_id", "option_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    poll_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    option_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # Nincs FK a users-re: a felhasználó törlésekor a szavazat megmarad (a `user_id` és a CHECK érintetlen),
    # csak a `isuserdeleted` kerül True-ra.
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    isuserdeleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false())
    is_anonymous: Mapped[bool] = mapped_column(Boolean, nullable=False)
