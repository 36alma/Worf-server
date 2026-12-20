from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, ValidationError, logger
from db.session import SessionLocal
from models import meeting_minutes_history_model, meeting_participant_model
from services.minutes.utils.guards import ensure_minutes_is_draft
from services.minutes.utils.presence import NormalizeAttendanceMode, NormalizePresenceNote


class CreateParticipant:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        minutes_id: UUID,
        role: meeting_participant_model.MeetingParticipantRole,
        actor_user_id: UUID | None,
        user_id: UUID | None = None,
        display_name: str | None = None,
        presence: meeting_participant_model.MeetingParticipantPresence | None = None,
        attendance_mode: meeting_participant_model.MeetingParticipantAttendanceMode | None = None,
        presence_note: str | None = None,
        group_role_name: str | None = None,
    ) -> UUID:
        """A `group_role_name` a hívó által kikeresett (vagy verzióváltásnál átvitt) snapshot -
        itt nem keresünk ki semmit, így egy új verzió az eredeti szerepkört őrzi meg."""
        if user_id is None and not (display_name or "").strip():
            raise ValidationError(
                ip=ip,
                message="A résztvevőhöz kötelező vagy egy user_id, vagy egy display_name.",
                extra={},
            )

        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_minutes = ensure_minutes_is_draft(Session, ip, minutes_id)
                    if user_id is not None:
                        existing = Session.query(meeting_participant_model.MeetingParticipant).filter(
                            meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                            meeting_participant_model.MeetingParticipant.user_id == user_id,
                        ).first()
                        if existing is not None:
                            raise DatabaseRecordError(
                                ip=ip,
                                message="A felhasználó már szerepel résztvevőként.",
                                extra={"minutes_id": str(minutes_id), "user_id": str(user_id)},
                            )
                    db_participant = meeting_participant_model.MeetingParticipant(
                        minutes_id=minutes_id,
                        user_id=user_id,
                        display_name=display_name,
                        role=role,
                        approval_status=(
                            meeting_participant_model.MeetingParticipantApprovalStatus.PENDING
                            if role == meeting_participant_model.MeetingParticipantRole.WITNESS
                            else None
                        ),
                        presence=presence,
                        attendance_mode=NormalizeAttendanceMode(presence, attendance_mode),
                        presence_note=NormalizePresenceNote(presence_note),
                        group_role_name=group_role_name,
                    )
                    Session.add(db_participant)
                    Session.flush()
                    Session.add(
                        meeting_minutes_history_model.MeetingMinutesHistory(
                            minutes_id=minutes_id,
                            group_id=db_minutes.group_id,
                            user_id=actor_user_id,
                            action_type=meeting_minutes_history_model
                            .MeetingMinutesHistoryActionType.PARTICIPANT_ADDED,
                            old_value=None,
                            new_value=display_name or str(user_id),
                        )
                    )
                    logger.info(ip, {"participant_id": str(db_participant.id)}, "Résztvevő hozzáadva.")
                    return db_participant.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message="Sikertelen résztvevő hozzáadás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba résztvevő hozzáadáskor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})
