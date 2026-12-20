from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import (
    MeetingParticipantPresence,
    event_attendance_model,
    event_invitation_model,
    event_rsvp_model,
    meeting_participant_model,
    user_model,
)
from services.minutes.utils.get.group_role import GetGroupRoleNames
from services.minutes.utils.presence import PresenceFromAttended


@dataclass
class AttendanceCandidate:
    user_id: UUID
    username: str
    full_name: str | None
    invitation_status: str | None
    attended: bool | None
    already_participant: bool
    rsvp_status: str | None = None
    attendance_note: str | None = None
    group_role_name: str | None = None
    suggested_presence: MeetingParticipantPresence | None = None


class GetCalendarAttendanceCandidates:
    """A jegyzőkönyvhöz kötött naptáresemény meghívottjainak / RSVP-zőinek /
    jelenlévőinek jelölt-listája - csak olvas, semmit nem ír adatbázisba. A frontend
    ebből épít kipipálható listát (ki volt ténylegesen ott, milyen szerepben); a
    tényleges résztvevő felvétele egy külön hívással (`confirm_participants_from_event`)
    történik, csak a kiválasztott felhasználókra.

    A hívó felelőssége ellenőrizni, hogy az esemény a jegyzőkönyv csoportjáé
    (`EnsureCalendarEventInGroup`).
    """
    def __new__(  # type: ignore[misc]
        cls, ip: str, minutes_id: UUID, event_id: UUID, group_id: UUID,
    ) -> list[AttendanceCandidate]:
        try:
            with SessionLocal() as Session:
                invitations = Session.query(event_invitation_model.EventInvitation).filter(
                    event_invitation_model.EventInvitation.event_id == event_id).all()
                rsvps = Session.query(event_rsvp_model.EventRsvp).filter(
                    event_rsvp_model.EventRsvp.event_id == event_id).all()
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
                rsvp_status_by_user: dict[UUID, str] = {rsvp.user_id: rsvp.status for rsvp in rsvps}
                attendance_by_user = {attendance.user_id: attendance for attendance in attendances}
                candidate_user_ids = (
                    set(invitation_status_by_user) | set(rsvp_status_by_user) | set(attendance_by_user)
                )
                if not candidate_user_ids:
                    return []

                users_by_id = {
                    user.id: user
                    for user in Session.query(user_model.User).filter(
                        user_model.User.id.in_(candidate_user_ids)).all()
                }
                group_role_names = GetGroupRoleNames(Session, group_id, candidate_user_ids)

                candidates: list[AttendanceCandidate] = []
                for user_id in candidate_user_ids:
                    user = users_by_id.get(user_id)
                    attendance = attendance_by_user.get(user_id)
                    attended = attendance.attended if attendance is not None else None
                    candidates.append(AttendanceCandidate(
                        user_id=user_id,
                        username=user.username if user is not None else "",
                        full_name=user.full_name if user is not None else None,
                        invitation_status=invitation_status_by_user.get(user_id),
                        attended=attended,
                        already_participant=user_id in existing_user_ids,
                        rsvp_status=rsvp_status_by_user.get(user_id),
                        attendance_note=attendance.note if attendance is not None else None,
                        group_role_name=group_role_names.get(user_id),
                        suggested_presence=PresenceFromAttended(attended),
                    ))
                return candidates
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Hiba a naptáresemény résztvevő-jelöltjeinek lekérdezésekor.",
                extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "event_id": str(event_id), "error_message": str(exc)},
            )


def serialize_attendance_candidate(candidate: AttendanceCandidate, encoded_user_id: str) -> dict[str, Any]:
    """Közös válaszforma a REST route-nak és az MCP toolnak (a user id-t a hívó kódolja)."""
    return {
        "user_id": encoded_user_id,
        "username": candidate.username,
        "full_name": candidate.full_name,
        "invitation_status": candidate.invitation_status,
        "rsvp_status": candidate.rsvp_status,
        "attended": candidate.attended,
        "attendance_note": candidate.attendance_note,
        "group_role_name": candidate.group_role_name,
        "suggested_presence": (
            candidate.suggested_presence.value if candidate.suggested_presence is not None else None),
        "already_participant": candidate.already_participant,
    }
