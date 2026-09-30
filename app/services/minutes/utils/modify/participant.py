from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import meeting_minutes_history_model, meeting_participant_model
from services.minutes.utils.guards import ensure_minutes_is_draft


class ModifyParticipant:
    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        participant_id: UUID,
        actor_user_id: UUID | None,
        role: meeting_participant_model.MeetingParticipantRole | None = None,
        display_name: str | None = None,
    ) -> list[str] | None:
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
                            ip=ip, message=f"(PARTICIPANT_ID:{participant_id}) A résztvevő nem található.")
                    db_minutes = ensure_minutes_is_draft(Session, ip, db_participant.minutes_id)

                    changes: list[str] = []
                    if role is not None and db_participant.role != role:
                        db_participant.role = role
                        if role == meeting_participant_model.MeetingParticipantRole.WITNESS:
                            db_participant.approval_status = (
                                meeting_participant_model.MeetingParticipantApprovalStatus.PENDING)
                        else:
                            db_participant.approval_status = None
                        changes.append("role")
                    if isinstance(display_name, str) and db_participant.display_name != display_name:
                        db_participant.display_name = display_name
                        changes.append("display_name")

                    if changes:
                        Session.add(
                            meeting_minutes_history_model.MeetingMinutesHistory(
                                minutes_id=db_minutes.id,
                                group_id=db_minutes.group_id,
                                user_id=actor_user_id,
                                action_type=meeting_minutes_history_model
                                .MeetingMinutesHistoryActionType.PARTICIPANT_MODIFIED,
                                old_value=None,
                                new_value=f"(PARTICIPANT_ID:{participant_id}) {', '.join(changes)}",
                            )
                        )
                        logger.info(
                            ip=ip,
                            e=(
                                f"(PARTICIPANT_ID:{participant_id}) Résztvevő módosítva. "
                                f"Változások: {', '.join(changes)}"
                            ),
                        )
                        return changes
                    return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message=(
                    f"(PARTICIPANT_ID:{participant_id}) Sikertelen résztvevő módosítás: "
                    f"integritási szabály sérül. {exc}"
                ),
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    f"(PARTICIPANT_ID:{participant_id}) Váratlan adatbázishiba "
                    f"résztvevő módosításakor: {exc}"
                ),
            )
