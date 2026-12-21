import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import BusinessRuleError, DatabaseError, DatabaseRecordError, config, logger
from db.session import SessionLocal
from models import PollOption, PollStatus
from services.poll.utils.common import MIN_OPTIONS_TO_ACTIVATE, load_poll
from services.poll.utils.notify import group_member_ids, notify_poll_activated, notify_poll_closed
from services.poll.utils.validate import check_choice_rules, clean_question


class PollModify:
    """Szavazás módosítása; visszaadja a módosult mezők nevét.

    - `DRAFT`: minden mező szerkeszthető.
    - `ACTIVE`: csak a `show_results_before_close` (a kérdés/szabályok a szavazók alatt nem változhatnak).
    - `CLOSED`: nem módosítható.
    `clear_max_choices=True` törli a korlátot (None = nem módosul).
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        poll_id: UUID,
        group_id: UUID,
        *,
        question: str | None = None,
        allow_multiple: bool | None = None,
        max_choices: int | None = None,
        clear_max_choices: bool = False,
        is_anonymous: bool | None = None,
        show_results_before_close: bool | None = None,
    ) -> list[str]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    if poll.status == PollStatus.CLOSED:
                        raise BusinessRuleError(
                            ip=ip, message="Lezárt szavazás módosítása.", extra={"poll_id": str(poll_id)},
                            client_message="Lezárt szavazás nem módosítható.")
                    rules_touched = clear_max_choices or any(
                        v is not None for v in (question, allow_multiple, max_choices, is_anonymous))
                    if poll.status == PollStatus.ACTIVE and rules_touched:
                        raise BusinessRuleError(
                            ip=ip, message="Aktív szavazás szabályainak módosítása.", extra={"poll_id": str(poll_id)},
                            client_message="Aktív szavazásnál csak az eredmény korai láthatósága módosítható.")

                    changes: list[str] = []
                    new_multiple = poll.allow_multiple if allow_multiple is None else allow_multiple
                    new_max = None if clear_max_choices else (max_choices if max_choices is not None else poll.max_choices)
                    if allow_multiple is False and max_choices is None:
                        new_max = None  # egyválasztósra váltáskor a korlát értelmét veszti
                    check_choice_rules(ip, new_multiple, new_max)

                    new_question = poll.question if question is None else clean_question(ip, question)
                    wanted: dict[str, Any] = {
                        "question": new_question,
                        "allow_multiple": new_multiple,
                        "max_choices": new_max,
                        "is_anonymous": poll.is_anonymous if is_anonymous is None else is_anonymous,
                        "show_results_before_close": (
                            poll.show_results_before_close if show_results_before_close is None
                            else show_results_before_close),
                    }
                    for field, value in wanted.items():
                        if getattr(poll, field) != value:
                            setattr(poll, field, value)
                            changes.append(field)
                    if changes:
                        logger.info(ip, {"changed_fields": changes, "poll_id": str(poll_id), "changes": [str(x) for x in changes]}, "Szavazás módosítva.")
                    return changes
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen szavazás módosítás.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="A szavazás módosítása nem sikerült, ütköző adat miatt.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba szavazás módosításakor.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt a szavazás módosításakor.")


class PollActivate:
    """`DRAFT` -> `ACTIVE`: legalább két opció kell, és a `max_choices` nem lehet több az opcióknál."""

    def __new__(cls, ip: str, poll_id: UUID, group_id: UUID, actor_user_id: UUID) -> None:  # type: ignore[misc]
        question = ""
        allow_multiple = False
        max_choices: int | None = None
        is_anonymous = False
        member_ids: list[UUID] = []
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    if poll.status != PollStatus.DRAFT:
                        raise BusinessRuleError(
                            ip=ip, message=f"Aktiválás {poll.status.value} állapotból.", extra={"poll_id": str(poll_id)},
                            client_message="Csak szerkesztés alatt álló szavazás indítható el.")
                    option_count = Session.query(PollOption.id).filter(PollOption.poll_id == poll_id).count()
                    if option_count < MIN_OPTIONS_TO_ACTIVATE:
                        raise BusinessRuleError(
                            ip=ip, message=f"Aktiválás {option_count} opcióval.", extra={"poll_id": str(poll_id)},
                            client_message=f"Legalább {MIN_OPTIONS_TO_ACTIVATE} opció kell a szavazás indításához.")
                    if poll.max_choices is not None and poll.max_choices > option_count:
                        raise BusinessRuleError(
                            ip=ip, message=f"max_choices ({poll.max_choices}) > opciók ({option_count}).", extra={"poll_id": str(poll_id)},
                            client_message="A maximális választások száma nem lehet több az opciók számánál.")
                    poll.status = PollStatus.ACTIVE
                    logger.info(ip, {"poll_id": str(poll_id)}, "Szavazás elindítva.")
                    question, allow_multiple, max_choices, is_anonymous = (
                        poll.question, poll.allow_multiple, poll.max_choices, poll.is_anonymous)
                    member_ids = group_member_ids(Session, group_id)
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba szavazás indításakor.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt a szavazás indításakor.")
        notify_poll_activated(
            ip, poll_id=poll_id, group_id=group_id, actor_user_id=actor_user_id, member_ids=member_ids,
            question=question, allow_multiple=allow_multiple, max_choices=max_choices, is_anonymous=is_anonymous)


class PollClose:
    """`ACTIVE` -> `CLOSED`, a lezárás idejének rögzítésével."""

    def __new__(cls, ip: str, poll_id: UUID, group_id: UUID, actor_user_id: UUID) -> None:  # type: ignore[misc]
        question = ""
        member_ids: list[UUID] = []
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id, lock=True)
                    if poll.status != PollStatus.ACTIVE:
                        raise BusinessRuleError(
                            ip=ip, message=f"Lezárás {poll.status.value} állapotból.", extra={"poll_id": str(poll_id)},
                            client_message="Csak aktív szavazás zárható le.")
                    poll.status = PollStatus.CLOSED
                    poll.closed_at = datetime.datetime.now(config.Timezone_OBJ)
                    logger.info(ip, {"poll_id": str(poll_id)}, "Szavazás lezárva.")
                    question = poll.question
                    member_ids = group_member_ids(Session, group_id)
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba szavazás lezárásakor.", extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt a szavazás lezárásakor.")
        notify_poll_closed(
            ip, poll_id=poll_id, group_id=group_id, actor_user_id=actor_user_id, member_ids=member_ids,
            question=question)
