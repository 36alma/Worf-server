from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import BusinessRuleError, DatabaseError, DatabaseRecordError, RecordNotFoundError, ValidationError, logger
from db.session import SessionLocal
from models import PollOption, PollStatus
from services.poll.utils.common import load_poll
from services.poll.utils.validate import clean_option_text


def _require_draft(ip: str, poll_id: UUID, status: PollStatus) -> None:
    if status != PollStatus.DRAFT:
        raise BusinessRuleError(
            ip=ip, message="Opció módosítása nem DRAFT szavazáson.", extra={"poll_id": str(poll_id), "status_value": str(status.value)},
            client_message="Az opciók csak szerkesztés alatt álló szavazáson módosíthatók.")


class PollOptionModify:
    """Opció szövegének módosítása; csak `DRAFT` szavazáson."""

    def __new__(cls, ip: str, poll_id: UUID, group_id: UUID, option_id: UUID, text: str) -> bool:  # type: ignore[misc]
        text = clean_option_text(ip, text)
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    _require_draft(ip, poll_id, poll.status)
                    option = Session.query(PollOption).filter(
                        PollOption.id == option_id, PollOption.poll_id == poll_id).first()
                    if option is None:
                        raise RecordNotFoundError(
                            ip=ip, message="Opció nem található.", extra={"poll_id": str(poll_id), "option_id": str(option_id)},
                            client_message="Az opció nem található.")
                    others = Session.query(PollOption.text).filter(
                        PollOption.poll_id == poll_id, PollOption.id != option_id)
                    if any(t.casefold() == text.casefold() for (t,) in others):
                        raise ValidationError(ip=ip, message="Ismétlődő opció.", extra={"poll_id": str(poll_id)},
                                              client_message="Ez az opció már szerepel a szavazásban.")
                    if option.text == text:
                        return False
                    option.text = text
                    logger.info(ip, {"poll_id": str(poll_id), "option_id": str(option_id)}, "Szavazási opció módosítva.")
                    return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba opció módosításakor.",
                extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "option_id": str(option_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt az opció módosításakor.")


class PollOptionReorder:
    """Az opciók átrendezése: `option_ids` pontosan a szavazás összes opcióját tartalmazza az új sorrendben."""

    def __new__(cls, ip: str, poll_id: UUID, group_id: UUID, option_ids: list[UUID]) -> None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    _require_draft(ip, poll_id, poll.status)
                    options = {o.id: o for o in Session.query(PollOption).filter(PollOption.poll_id == poll_id)}
                    if len(option_ids) != len(set(option_ids)) or set(option_ids) != set(options):
                        raise ValidationError(
                            ip=ip, message="Az átrendezés nem a teljes opciólistát tartalmazza.", extra={"poll_id": str(poll_id)},
                            client_message="Az átrendezéshez a szavazás összes opcióját meg kell adni, egyszer-egyszer.")
                    # A (poll_id, position) egyedi és nem DEFERRABLE: előbb ideiglenes negatív pozíciók.
                    for index, option_id in enumerate(option_ids, start=1):
                        options[option_id].position = -index
                    Session.flush()
                    for index, option_id in enumerate(option_ids, start=1):
                        options[option_id].position = index
                    logger.info(ip, {"poll_id": str(poll_id)}, "Szavazási opciók átrendezve.")
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen opció átrendezés.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Az átrendezés nem sikerült, próbáld újra.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba opciók átrendezésekor.",
                extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt az opciók átrendezésekor.")
