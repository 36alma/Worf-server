"""Eseménymeghívás elfogadása / elutasítása az inboxból."""
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import NotificationInboxItem, event_invitation_model, group_calendar_event_model, group_calendar_model
from services.group.group import Group
from services.group.utils.get.calendar.event.response_window import EventResponseClosedReason
from services.notifiers.inbox.actions.base import (
    STATUS_COMPLETED,
    STATUS_EXPIRED,
    STATUS_FORBIDDEN,
    STATUS_PENDING,
    ActionState,
)
from services.permissions.group_scope import UserIdsWithGroupPermissions

# Ugyanaz a jog, amit a REST route (`/v1/group/calendar/event/invite/respond`) is megkövetel.
RSVP_PERMISSION = "group.calendar.event.rsvp"
ACTION_TO_STATUS: dict[str, str] = {"ACCEPT": "ACCEPTED", "DECLINE": "DECLINED"}


class EventInvitationAction:
    kind = "EVENT_INVITATION"
    actions: tuple[str, ...] = ("ACCEPT", "DECLINE")

    def evaluate(self, ip: str, item: NotificationInboxItem, user_id: UUID) -> ActionState:
        if item.entity_id is None or item.group_id is None:
            return ActionState(STATUS_EXPIRED)
        state = self._invitation_state(ip, item.entity_id, item.group_id, user_id)
        if state is not None:
            return state
        if user_id not in UserIdsWithGroupPermissions(ip, item.group_id, [user_id], [RSVP_PERMISSION]):
            return ActionState(STATUS_FORBIDDEN)
        return ActionState(STATUS_PENDING, available=self.actions)

    def execute(self, ip: str, item: NotificationInboxItem, user_id: UUID, action: str) -> str:
        status = ACTION_TO_STATUS[action]
        if item.entity_id is None or item.group_id is None:
            raise ValueError("Az eseménymeghívás inbox-elemének nincs esemény- vagy csoportkontextusa.")
        Group().respond_event_invitation_core(
            ip=ip, group_id=item.group_id, group_calendar_event_id=item.entity_id, user_id=user_id, status=status)
        return status

    @staticmethod
    def _invitation_state(ip: str, event_id: UUID, group_id: UUID, user_id: UUID) -> ActionState | None:
        """A meghívás és az esemény állapota; None, ha a meghívás még megválaszolható."""
        Invitation = event_invitation_model.EventInvitation
        Event = group_calendar_event_model.GroupCalendarEvent
        Calendar = group_calendar_model.GroupCalendar
        try:
            with SessionLocal() as Session:
                invitation_status = Session.query(Invitation.status).filter(
                    Invitation.event_id == event_id, Invitation.invited_user_id == user_id).scalar()
                if invitation_status is None:
                    # A meghívást visszavonták, vagy az eseményt törölték (CASCADE).
                    return ActionState(STATUS_EXPIRED)
                if invitation_status != "PENDING":
                    return ActionState(STATUS_COMPLETED, result=invitation_status)
                db_event = Session.query(Event).join(Calendar, Calendar.id == Event.calendar_id).filter(
                    Event.id == event_id, Calendar.group_id == group_id).first()
                if db_event is None or db_event.kind != "SINGLE" or EventResponseClosedReason(db_event) is not None:
                    return ActionState(STATUS_EXPIRED)
        except SQLAlchemyError as exc:
            raise DatabaseError(ip=ip, message="Meghívás állapotának lekérdezése sikertelen.", extra={"error_type": type(exc).__name__, "event_id": str(event_id), "error_message": str(exc)})
        return None
