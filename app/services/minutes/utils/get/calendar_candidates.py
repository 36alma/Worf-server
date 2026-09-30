from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import event_attendance_model, event_invitation_model, meeting_participant_model, user_model


@dataclass
class AttendanceCandidate:
    user_id: UUID
    username: str
    full_name: str | None
    invitation_status: str | None
    attended: bool | None
    already_participant: bool


class GetCalendarAttendanceCandidates:
    """A jegyzőkönyvhöz kötött naptáresemény meghívottjainak/jelenlévőinek
    jelölt-listája - csak olvas, semmit nem ír adatbázisba. A frontend ebből
    épít kipipálható listát (ki volt ténylegesen ott); a tényleges résztvevő
    felvétele egy külön hívással (`ConfirmParticipantsFromEvent`) történik,
    csak a kiválasztott felhasználókra.
    """
    def __new__(  # type: ignore[misc]
        cls, ip: str, minutes_id: UUID, event_id: UUID,
    ) -> list[AttendanceCandidate]:
        try:
            with SessionLocal() as Session:
                invitations = Session.query(event_invitation_model.EventInvitation).filter(
                    event_invitation_model.EventInvitation.event_id == event_id).all()
                attendances = Session.query(event_attendance_model.EventAttendance).filter(
                    event_attendance_model.EventAttendance.event_id == event_id).all()
                existing_user_ids = {
                    p.user_id
                    for p in Session.query(meeting_participant_model.MeetingParticipant).filter(
                        meeting_participant_model.MeetingParticipant.minutes_id == minutes_id).all()
                    if p.user_id is not None
                }

                invitation_status_by_user: dict[UUID, str] = {
                    invitation.invited_user_id: invitation.status for invitation in invitations
                }
                attended_by_user: dict[UUID, bool] = {
                    attendance.user_id: attendance.attended for attendance in attendances
                }
                candidate_user_ids = set(invitation_status_by_user) | set(attended_by_user)
                if not candidate_user_ids:
                    return []

                users_by_id = {
                    user.id: user
                    for user in Session.query(user_model.User).filter(
                        user_model.User.id.in_(candidate_user_ids)).all()
                }

                return [
                    AttendanceCandidate(
                        user_id=user_id,
                        username=users_by_id[user_id].username if user_id in users_by_id else "",
                        full_name=users_by_id[user_id].full_name if user_id in users_by_id else None,
                        invitation_status=invitation_status_by_user.get(user_id),
                        attended=attended_by_user.get(user_id),
                        already_participant=user_id in existing_user_ids,
                    )
                    for user_id in candidate_user_ids
                ]
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message=(
                    f"(MINUTES_ID:{minutes_id} EVENT_ID:{event_id}) Hiba a naptáresemény "
                    f"résztvevő-jelöltjeinek lekérdezésekor: {exc}"
                ),
            )
