import math
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, ValidationError
from db.session import SessionLocal
from models import (
    MeetingMinutesStatus,
    MeetingParticipantApprovalStatus,
    MeetingParticipantRole,
    meeting_minutes_model,
    meeting_participant_model,
)
from schemas.JSON.minutes.meeting_minutes import MeetingMinutesSchema
from services.permissions.group_scope import GroupIdsWithPermissions
from services.minutes.utils.eligibility import WITNESS_PERMISSIONS

MinutesRow = meeting_minutes_model.MeetingMinutes
ParticipantRow = meeting_participant_model.MeetingParticipant


def _waiting_for_user_filters(user_id: UUID) -> list[ColumnElement[bool]]:
    """PENDING_APPROVAL jegyzőkönyvek, ahol a felhasználó WITNESS, és még PENDING."""
    return [
        MinutesRow.status == MeetingMinutesStatus.PENDING_APPROVAL,
        ParticipantRow.user_id == user_id,
        ParticipantRow.role == MeetingParticipantRole.WITNESS,
        ParticipantRow.approval_status == MeetingParticipantApprovalStatus.PENDING,
    ]


def _page(
    ip: str, filters: list[ColumnElement[bool]], page_number: int, load_number: int, context: dict[str, str],
) -> dict[str, Any]:
    if page_number <= 0:
        raise ValidationError(ip=ip, message="Az oldalszámnak legalább 1-nek kell lennie.", extra={})
    if not 1 <= load_number <= 100:
        raise ValidationError(ip=ip, message="A betöltési méret 1 és 100 között kell legyen.", extra={})
    try:
        with SessionLocal() as Session:
            with Session.begin():
                base_query = Session.query(MinutesRow).join(ParticipantRow, ParticipantRow.minutes_id == MinutesRow.id)
                total_minutes = base_query.filter(*filters).count()
                total_pages = math.ceil(total_minutes / load_number) if total_minutes else 0
                db_rows = (
                    base_query.filter(*filters)
                    .order_by(MinutesRow.meeting_date.desc())
                    .offset((page_number - 1) * load_number)
                    .limit(load_number)
                    .all()
                )
                return {
                    "minutes": [MeetingMinutesSchema.model_validate(row) for row in db_rows],
                    "total_minutes": total_minutes,
                    "total_pages": total_pages,
                    "current_page": page_number,
                }
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Hiba a hitelesítésre váró jegyzőkönyvek lekérdezésekor.",
            extra={**context, "error_type": type(exc).__name__, "error_message": str(exc)})


def ListPendingWitnessMinutes(
    ip: str, group_id: UUID, user_id: UUID, page_number: int = 1, load_number: int = 20,
) -> dict[str, Any]:
    """A hívóra váró szavazások egy csoportban."""
    return _page(
        ip, [MinutesRow.group_id == group_id, *_waiting_for_user_filters(user_id)],
        page_number, load_number, {"group_id": str(group_id), "user_id": str(user_id)})


def ListPendingWitnessMinutesAllGroups(
    ip: str, user_id: UUID, page_number: int = 1, load_number: int = 20,
) -> dict[str, Any]:
    """A hívóra váró szavazások minden csoportban - egy globális "Teendőim" nézethez.

    A jogosultság a LEKÉRDEZÉSBEN van (nem utólagos szűrés): csak azokból a csoportokból jönnek
    jegyzőkönyvek, ahol a hívó jelenleg is aktív tag, és a szerepköre `read` ÉS `approve` joggal is
    rendelkezik. Aki kilépett a csoportból vagy elvesztette a jogot, annak a csoport jegyzőkönyvei
    (tárgy, dátum) nem szivároghatnak ki, akkor sem, ha még függő hitelesítőként szerepel."""
    eligible_groups = GroupIdsWithPermissions(user_id, WITNESS_PERMISSIONS)
    return _page(
        ip, [MinutesRow.group_id.in_(eligible_groups), *_waiting_for_user_filters(user_id)],
        page_number, load_number, {"user_id": str(user_id)})
