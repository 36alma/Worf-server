from typing import Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import meeting_minutes_history_model, meeting_participant_model
from services.minutes.utils.guards import ensure_minutes_is_draft


class DeleteParticipant:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        participant_id: UUID,
        actor_user_id: UUID | None,
    ) -> Literal[True]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_participant = Session.query(
                        meeting_participant_model.MeetingParticipant
                    ).filter(
                        meeting_participant_model.MeetingParticipant.id == participant_id,
                    ).first()
                    if db_participant is None:
                        raise RecordNotFoundError(
                            ip=ip, message="A résztvevő nem található.", extra={"participant_id": str(participant_id)})
                    db_minutes = ensure_minutes_is_draft(Session, ip, db_participant.minutes_id)
                    Session.add(
                        meeting_minutes_history_model.MeetingMinutesHistory(
                            minutes_id=db_minutes.id,
                            group_id=db_minutes.group_id,
                            user_id=actor_user_id,
                            action_type=meeting_minutes_history_model
                            .MeetingMinutesHistoryActionType.PARTICIPANT_REMOVED,
                            old_value=db_participant.display_name or str(db_participant.user_id),
                            new_value=None,
                        )
                    )
                    Session.delete(db_participant)
                    logger.info(ip, {"participant_id": str(participant_id)}, "Résztvevő eltávolítva.")
            return True
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Váratlan adatbázishiba résztvevő eltávolításakor.",
                extra={"error_type": type(exc).__name__, "participant_id": str(participant_id), "error_message": str(exc)},
            )
