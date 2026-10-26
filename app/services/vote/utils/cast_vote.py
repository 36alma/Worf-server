from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import BusinessRuleError, DatabaseError, DuplicateEntryError, ValidationError, logger
from db.session import SessionLocal
from models import Poll, PollOption, PollStatus, Vote, VoteParticipation
from services.poll.utils.common import load_poll


def record_vote(session: Session, ip: str, poll: Poll, user_id: UUID, option_ids: list[UUID]) -> None:
    """A szabályok ellenőrzése és a részvétel + szavazatok beírása a hívó tranzakciójában (commit nélkül)."""
    poll_id = poll.id
    if not option_ids or len(set(option_ids)) != len(option_ids):
        raise ValidationError(ip=ip, message=f"(POLL_ID:{poll_id}) Üres vagy ismétlődő opciólista.",
                              client_message="Legalább egy opciót válassz, ismétlődés nélkül.")
    if poll.status != PollStatus.ACTIVE:
        raise BusinessRuleError(
            ip=ip, message=f"(POLL_ID:{poll_id}) Szavazás {poll.status.value} állapotban.",
            client_message="Erre a szavazásra jelenleg nem lehet szavazni.")
    limit = (poll.max_choices or len(option_ids)) if poll.allow_multiple else 1
    if len(option_ids) > limit:
        raise BusinessRuleError(
            ip=ip, message=f"(POLL_ID:{poll_id}) {len(option_ids)} választás, limit {limit}.",
            client_message=f"Legfeljebb {limit} opciót választhatsz.")
    valid = {o for (o,) in session.query(PollOption.id).filter(
        PollOption.poll_id == poll_id, PollOption.id.in_(option_ids))}
    if valid != set(option_ids):
        raise ValidationError(ip=ip, message=f"(POLL_ID:{poll_id}) Idegen opció a szavazatban.",
                              client_message="Érvénytelen opció.")
    session.add(VoteParticipation(poll_id=poll_id, user_id=user_id))
    session.flush()
    for option_id in option_ids:
        session.add(Vote(
            poll_id=poll_id, option_id=option_id, is_anonymous=poll.is_anonymous,
            user_id=None if poll.is_anonymous else user_id))
    session.flush()


class VoteCast:
    """Szavazat leadása aktív szavazáson.

    A részvétel (`VoteParticipation`) és a szavazatok egy tranzakcióban kerülnek be; a `(poll_id, user_id)`
    egyediség miatt párhuzamos kérésből is csak az egyik mehet át. Anonim szavazásnál a `Vote.user_id` NULL.
    """

    def __new__(  # type: ignore[misc]
        cls, ip: str, poll_id: UUID, group_id: UUID, user_id: UUID, option_ids: list[UUID],
    ) -> None:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id)
                    record_vote(Session, ip, poll, user_id, option_ids)
                    # Anonim szavazásnál szándékosan nem naplózzuk a választást.
                    logger.info(ip=ip, e=f"(POLL_ID:{poll_id} USER_ID:{user_id}) Szavazat leadva.")
        except IntegrityError as exc:
            raise DuplicateEntryError(
                ip=ip, message=f"(POLL_ID:{poll_id} USER_ID:{user_id}) Dupla szavazat vagy integritási hiba: {exc}",
                client_message="Erre a szavazásra már szavaztál.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(POLL_ID:{poll_id}) Váratlan adatbázishiba szavazáskor: {exc}",
                client_message="Adatbázishiba történt a szavazáskor.")
