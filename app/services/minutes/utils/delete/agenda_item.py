from typing import Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, logger
from db.session import SessionLocal
from models import meeting_minutes_history_model
from services.minutes.utils.guards import ensure_agenda_item_minutes_is_draft


class DeleteAgendaItem:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        agenda_item_id: UUID,
        actor_user_id: UUID | None,
    ) -> Literal[True]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_agenda_item, db_minutes = ensure_agenda_item_minutes_is_draft(
                        Session, ip, agenda_item_id)
                    Session.add(
                        meeting_minutes_history_model.MeetingMinutesHistory(
                            minutes_id=db_minutes.id,
                            group_id=db_minutes.group_id,
                            user_id=actor_user_id,
                            action_type=meeting_minutes_history_model
                            .MeetingMinutesHistoryActionType.AGENDA_ITEM_REMOVED,
                            old_value=db_agenda_item.title,
                            new_value=None,
                        )
                    )
                    Session.delete(db_agenda_item)
                    logger.info(
                        ip, {"agenda_item_id": str(agenda_item_id)}, "Napirendi pont törölve.")
            return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba napirendi pont törlésekor.",
                extra={"error_type": type(exc).__name__, "agenda_item_id": str(agenda_item_id), "error_message": str(exc)},
            )
