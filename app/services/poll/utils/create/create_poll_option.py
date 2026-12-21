from uuid import UUID

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import BusinessRuleError, DatabaseError, DatabaseRecordError, ValidationError, logger
from db.session import SessionLocal
from models import PollOption, PollStatus
from services.poll.utils.common import load_poll
from services.poll.utils.validate import clean_option_text


class PollOptionCreate:
    """Új opció felvétele a szavazás végére; csak `DRAFT` szavazáshoz."""

    def __new__(cls, ip: str, poll_id: UUID, group_id: UUID, text: str) -> UUID:  # type: ignore[misc]
        text = clean_option_text(ip, text)
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    if poll.status != PollStatus.DRAFT:
                        raise BusinessRuleError(
                            ip=ip, message="Opció felvétele nem DRAFT szavazáshoz.", extra={"poll_id": str(poll_id)},
                            client_message="Opciót csak szerkesztés alatt álló szavazáshoz lehet felvenni.")
                    existing = [
                        t.casefold() for (t,) in Session.query(PollOption.text).filter(PollOption.poll_id == poll_id)]
                    if text.casefold() in existing:
                        raise ValidationError(ip=ip, message="Ismétlődő opció.", extra={"poll_id": str(poll_id)},
                                              client_message="Ez az opció már szerepel a szavazásban.")
                    last = Session.query(func.max(PollOption.position)).filter(PollOption.poll_id == poll_id).scalar()
                    option = PollOption(poll_id=poll_id, text=text, position=(last or 0) + 1)
                    Session.add(option)
                    Session.flush()
                    option_id = option.id
                    logger.info(ip, {"poll_id": str(poll_id), "option_id": str(option_id)}, "Szavazási opció létrehozva.")
                    return option_id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen opció létrehozás.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Az opció mentése nem sikerült, ütköző adat miatt. Próbáld újra.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba opció létrehozásakor.",
                extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt az opció létrehozásakor.")
