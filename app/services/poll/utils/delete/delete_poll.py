from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, logger
from db.session import SessionLocal
from services.poll.utils.common import load_poll


class PollDelete:
    """Szavazás törlése státusztól függetlenül; az opciókat, szavazatokat, részvételeket és tokeneket a DB
    kaszkádja viszi."""

    def __new__(cls, ip: str, poll_id: UUID, group_id: UUID) -> bool:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    Session.delete(poll)
                    logger.info(ip=ip, e=f"(POLL_ID:{poll_id} GROUP_ID:{group_id}) Szavazás törölve.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(POLL_ID:{poll_id}) Váratlan adatbázishiba szavazás törlésekor: {exc}",
                client_message="Adatbázishiba történt a szavazás törlésekor.")
