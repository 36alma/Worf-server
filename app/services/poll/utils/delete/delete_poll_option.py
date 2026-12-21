from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import BusinessRuleError, DatabaseError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import PollOption, PollStatus
from services.poll.utils.common import load_poll


class PollOptionDelete:
    """Opció törlése; csak `DRAFT` szavazáson (ott még nem lehet szavazat). A pozíciók között maradhat lyuk."""

    def __new__(cls, ip: str, poll_id: UUID, group_id: UUID, option_id: UUID) -> bool:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    if poll.status != PollStatus.DRAFT:
                        raise BusinessRuleError(
                            ip=ip, message="Opció törlése nem DRAFT szavazáson.", extra={"poll_id": str(poll_id), "status_value": str(poll.status.value)},
                            client_message="Opciót csak szerkesztés alatt álló szavazáson lehet törölni.")
                    option = Session.query(PollOption).filter(
                        PollOption.id == option_id, PollOption.poll_id == poll_id).first()
                    if option is None:
                        raise RecordNotFoundError(
                            ip=ip, message="Opció nem található.", extra={"poll_id": str(poll_id), "option_id": str(option_id)},
                            client_message="Az opció nem található.")
                    Session.delete(option)
                    logger.info(ip, {"poll_id": str(poll_id), "option_id": str(option_id)}, "Szavazási opció törölve.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba opció törlésekor.",
                extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "option_id": str(option_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt az opció törlésekor.")
