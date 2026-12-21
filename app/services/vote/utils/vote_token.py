import datetime
import secrets
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import (
    BusinessRuleError, DatabaseError, DatabaseRecordError, DuplicateEntryError, InvalidTokenError,
    RecordNotFoundError, ValidationError, config, logger, passwordmanger,
)
from db.session import SessionLocal
from models import Poll, PollStatus, VoteToken
from models.group.group_members_models import GroupMembers
from services.poll.utils.common import load_poll
from services.poll.utils.notify import notify_vote_token_issued
from services.vote.utils.cast_vote import record_vote

LOOKUP_ID_BYTES = 16
SECRET_BYTES = 32


def _now() -> datetime.datetime:
    return datetime.datetime.now(config.Timezone_OBJ)


class VoteTokenIssue:
    """Szavazó token kiadása egy csoporttagnak egy szavazásra. A nyers token (`lookup_id.secret`) csak ennek a
    hívásnak a visszatérési értékében létezik, az adatbázisban csak a titok Argon2-hashe van. Az azonos
    szavazásra és felhasználóra korábban kiadott, még fel nem használt tokenek visszavonódnak."""

    def __new__(  # type: ignore[misc]
        cls, ip: str, poll_id: UUID, group_id: UUID, user_id: UUID, actor_user_id: UUID, ttl_hours: int = 72,
    ) -> tuple[str, datetime.datetime]:
        if ttl_hours < 1:
            raise ValidationError(ip=ip, message="Érvénytelen token élettartam.", extra={"ttl_hours": str(ttl_hours)},
                                  client_message="A token élettartama legalább 1 óra.")
        lookup_id = secrets.token_urlsafe(LOOKUP_ID_BYTES)
        secret = secrets.token_urlsafe(SECRET_BYTES)
        token_hash = passwordmanger.Hasher(secret)
        now = _now()
        expires_at = now + datetime.timedelta(hours=ttl_hours)
        question = ""
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    question = poll.question
                    if poll.status == PollStatus.CLOSED:
                        raise BusinessRuleError(
                            ip=ip, message="Token kiadása lezárt szavazásra.", extra={"poll_id": str(poll_id)},
                            client_message="Lezárt szavazásra nem adható ki token.")
                    is_member = Session.query(GroupMembers.id).filter(
                        GroupMembers.group_id == group_id, GroupMembers.user_id == user_id).first()
                    if is_member is None:
                        raise RecordNotFoundError(
                            ip=ip, message="Token nem tag részére.", extra={"group_id": str(group_id), "user_id": str(user_id)},
                            client_message="A felhasználó nem tagja a csoportnak.")
                    Session.query(VoteToken).filter(
                        VoteToken.poll_id == poll_id, VoteToken.user_id == user_id,
                        VoteToken.used_at.is_(None), VoteToken.revoked_at.is_(None),
                    ).update({VoteToken.revoked_at: now}, synchronize_session=False)
                    Session.add(VoteToken(poll_id=poll_id, user_id=user_id, lookup_id=lookup_id,
                                          token_hash=token_hash, expires_at=expires_at))
                    logger.info(ip, {"poll_id": str(poll_id), "user_id": str(user_id)}, "Szavazó token kiadva.")
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen token kiadás.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="A token kiadása nem sikerült, próbáld újra.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba token kiadásakor.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt a token kiadásakor.")
        notify_vote_token_issued(
            ip, poll_id=poll_id, group_id=group_id, actor_user_id=actor_user_id, user_id=user_id,
            question=question, expires_at=expires_at)
        return f"{lookup_id}.{secret}", expires_at


class VoteTokenRevoke:
    """A felhasználó még fel nem használt tokenjeinek visszavonása egy szavazásra; a visszavont darabszámot adja."""

    def __new__(cls, ip: str, poll_id: UUID, group_id: UUID, user_id: UUID) -> int:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    load_poll(Session, ip, poll_id, group_id)
                    count = Session.query(VoteToken).filter(
                        VoteToken.poll_id == poll_id, VoteToken.user_id == user_id,
                        VoteToken.used_at.is_(None), VoteToken.revoked_at.is_(None),
                    ).update({VoteToken.revoked_at: _now()}, synchronize_session=False)
                    logger.info(ip, {"count": count, "poll_id": str(poll_id), "user_id": str(user_id)}, "Szavazó tokenek visszavonva.")
                    return count
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba token visszavonásakor.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt a token visszavonásakor.")


class VoteCastWithToken:
    """Szavazás bejelentkezés nélkül, szavazó tokennel. A token felhasználása és a szavazat egy tranzakcióban
    történik, ezért sikertelen szavazás (pl. érvénytelen opció) nem égeti el a tokent. Minden token-hiba
    ugyanazt az általános 401-et adja, hogy ne derüljön ki, melyik feltétel nem teljesült."""

    def __new__(cls, ip: str, raw_token: str, option_ids: list[UUID]) -> None:  # type: ignore[misc]
        lookup_id, _, secret = raw_token.partition(".")
        if not lookup_id or not secret:
            raise InvalidTokenError(ip=ip, message="Hibás formátumú szavazó token.", extra={})
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    row = Session.query(VoteToken).filter(VoteToken.lookup_id == lookup_id).first()
                    if row is None or not passwordmanger.Check(row.token_hash, secret):
                        raise InvalidTokenError(ip=ip, message="Ismeretlen vagy hibás szavazó token.", extra={})
                    now = _now()
                    consumed = Session.query(VoteToken).filter(
                        VoteToken.id == row.id, VoteToken.used_at.is_(None),
                        VoteToken.revoked_at.is_(None), VoteToken.expires_at > now,
                    ).update({VoteToken.used_at: now}, synchronize_session=False)
                    if consumed != 1:
                        raise InvalidTokenError(
                            ip=ip, message="Lejárt, visszavont vagy már felhasznált token.", extra={"poll_id": str(row.poll_id)})
                    poll = Session.query(Poll).filter(Poll.id == row.poll_id).first()
                    still_member = poll is not None and Session.query(GroupMembers.id).filter(
                        GroupMembers.group_id == poll.group_id, GroupMembers.user_id == row.user_id).first()
                    if poll is None or not still_member:
                        raise InvalidTokenError(ip=ip, message="Token tag nélkül/szavazás nélkül.", extra={"poll_id": str(row.poll_id)})
                    record_vote(Session, ip, poll, row.user_id, option_ids)
                    logger.info(ip, {"poll_id": str(poll.id)}, "Szavazat leadva tokennel.")
        except IntegrityError as exc:
            raise DuplicateEntryError(
                ip=ip, message="Dupla szavazat tokennel vagy integritási hiba.", extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                client_message="Erre a szavazásra már szavaztál.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba token szavazáskor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                client_message="Adatbázishiba történt a szavazáskor.")
