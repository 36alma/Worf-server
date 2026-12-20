from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, ValidationError, logger
from db.session import SessionLocal
from models import Poll, PollOption, PollStatus
from services.poll.utils.validate import check_choice_rules, clean_option_text, clean_question


def clean_options(ip: str, options: list[str]) -> list[str]:
    cleaned = [clean_option_text(ip, text) for text in options]
    if len({text.casefold() for text in cleaned}) != len(cleaned):
        raise ValidationError(ip=ip, message="Ismétlődő szavazási opciók.", extra={},
                              client_message="Az opciók nem ismétlődhetnek.")
    return cleaned


class PollCreate:
    """Új szavazás létrehozása `DRAFT` állapotban, opcionálisan a kezdő opciókkal egy tranzakcióban."""

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        *,
        group_id: UUID,
        created_by: UUID | None,
        question: str,
        options: list[str] | None = None,
        allow_multiple: bool = False,
        max_choices: int | None = None,
        is_anonymous: bool = False,
        show_results_before_close: bool = False,
    ) -> UUID:
        question = clean_question(ip, question)
        check_choice_rules(ip, allow_multiple, max_choices)
        option_texts = clean_options(ip, options or [])

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = Poll(
                        group_id=group_id,
                        created_by=created_by,
                        question=question,
                        allow_multiple=allow_multiple,
                        max_choices=max_choices,
                        is_anonymous=is_anonymous,
                        show_results_before_close=show_results_before_close,
                        status=PollStatus.DRAFT,
                    )
                    Session.add(poll)
                    Session.flush()
                    for position, text in enumerate(option_texts, start=1):
                        Session.add(PollOption(poll_id=poll.id, text=text, position=position))
                    poll_id = poll.id
                    logger.info(ip, {"poll_id": str(poll_id), "group_id": str(group_id)}, "Szavazás létrehozva.")
                    return poll_id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen szavazás létrehozás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                client_message="A szavazás mentése nem sikerült, ütköző adat miatt.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba szavazás létrehozásakor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                client_message="Adatbázishiba történt a szavazás létrehozásakor.")
