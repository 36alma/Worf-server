from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, logger
from db.session import SessionLocal
from models import meeting_minutes_history_model
from services.minutes.utils.guards import ensure_agenda_item_minutes_is_draft


_FIELD_SPECS: list[tuple[str, type]] = [
    ("sort_order", int),
    ("title", str),
    ("content_html", str),
    ("presenter_id", UUID),
]


class ModifyAgendaItem:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        agenda_item_id: UUID,
        actor_user_id: UUID | None,
        sort_order: int | None = None,
        title: str | None = None,
        content_html: str | None = None,
        presenter_id: UUID | None = None,
    ) -> list[str] | None:
        field_values: dict[str, object] = {
            "sort_order": sort_order,
            "title": title,
            "content_html": content_html,
            "presenter_id": presenter_id,
        }
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_agenda_item, db_minutes = ensure_agenda_item_minutes_is_draft(
                        Session, ip, agenda_item_id)

                    changes: list[str] = []
                    for field_name, field_type in _FIELD_SPECS:
                        value = field_values[field_name]
                        if isinstance(value, field_type):
                            old_value = getattr(db_agenda_item, field_name)
                            if old_value != value:
                                setattr(db_agenda_item, field_name, value)
                                changes.append(field_name)

                    if changes:
                        Session.add(
                            meeting_minutes_history_model.MeetingMinutesHistory(
                                minutes_id=db_minutes.id,
                                group_id=db_minutes.group_id,
                                user_id=actor_user_id,
                                action_type=meeting_minutes_history_model
                                .MeetingMinutesHistoryActionType.AGENDA_ITEM_MODIFIED,
                                old_value=None,
                                new_value=f"(AGENDA_ITEM_ID:{agenda_item_id}) {', '.join(changes)}",
                            )
                        )
                        logger.info(
                            ip=ip,
                            e=(
                                f"(AGENDA_ITEM_ID:{agenda_item_id}) Napirendi pont módosítva. "
                                f"Változások: {', '.join(changes)}"
                            ),
                        )
                        return changes
                    return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message=(
                    f"(AGENDA_ITEM_ID:{agenda_item_id}) Sikertelen napirendi pont módosítás: "
                    f"integritási szabály sérül. {exc}"
                ),
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    f"(AGENDA_ITEM_ID:{agenda_item_id}) Váratlan adatbázishiba "
                    f"napirendi pont módosításakor: {exc}"
                ),
            )
