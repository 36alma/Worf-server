from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, ValidationError, logger
from db.session import SessionLocal
from models import meeting_agenda_item_model, meeting_minutes_history_model
from services.minutes.utils.guards import ensure_minutes_is_draft


class CreateAgendaItem:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        minutes_id: UUID,
        sort_order: int,
        title: str,
        content_html: str | None,
        presenter_id: UUID | None,
        actor_user_id: UUID | None,
    ) -> UUID:
        if not title.strip():
            raise ValidationError(ip=ip, message="A napirendi pont címe nem lehet üres.")

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_minutes = ensure_minutes_is_draft(Session, ip, minutes_id)
                    db_agenda_item = meeting_agenda_item_model.MeetingAgendaItem(
                        minutes_id=minutes_id,
                        sort_order=sort_order,
                        title=title.strip(),
                        content_html=content_html,
                        presenter_id=presenter_id,
                    )
                    Session.add(db_agenda_item)
                    Session.flush()
                    Session.add(
                        meeting_minutes_history_model.MeetingMinutesHistory(
                            minutes_id=minutes_id,
                            group_id=db_minutes.group_id,
                            user_id=actor_user_id,
                            action_type=meeting_minutes_history_model
                            .MeetingMinutesHistoryActionType.AGENDA_ITEM_ADDED,
                            old_value=None,
                            new_value=title.strip(),
                        )
                    )
                    logger.info(
                        ip=ip,
                        e=f"(AGENDA_ITEM_ID:{db_agenda_item.id}) Napirendi pont létrehozva.")
                    return db_agenda_item.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message=f"Sikertelen napirendi pont létrehozás: integritási szabály sérül. {exc}",
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"Váratlan adatbázishiba napirendi pont létrehozáskor: {exc}")
