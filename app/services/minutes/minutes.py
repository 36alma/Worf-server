import asyncio
import datetime
from dataclasses import dataclass
from enum import Enum
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from conf.notifiers.structures.minutes.mention import UserMentionedInMinutes
from conf.notifiers.structures.minutes.minutes_approved import MinutesApproved
from conf.notifiers.structures.minutes.minutes_finalized import MinutesFinalized
from conf.notifiers.structures.minutes.minutes_recalled import MinutesRecalled
from conf.notifiers.structures.minutes.minutes_rejected import MinutesRejected
from core import DatabaseError, PermissionDeniedError, RecordNotFoundError, ValidationError, config, logger
from db.session import SessionLocal
from models import (
    MeetingMinutesStatus,
    MeetingParticipantAttendanceMode,
    MeetingParticipantPresence,
    MeetingParticipantRole,
    event_attendance_model,
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
)
from models.files.files import Files
from schemas.JSON.minutes.detail import MeetingMinutesDetailSchema, MinutesViewerSchema
from schemas.JSON.minutes.meeting_minutes import MeetingMinutesSchema
from services.group.utils.get.group_id import GroupID
from services.group.utils.get.group_name import GetGroupName
from services.minutes.utils import eligibility
from services.minutes.utils.calendar_link import EnsureCalendarEventInGroup
from services.minutes.utils.create.agenda_item import CreateAgendaItem
from services.minutes.utils.create.attachment import LinkAttachment
from services.minutes.utils.create.minutes import CreateMeetingMinutes
from services.minutes.utils.create.participant import CreateParticipant
from services.minutes.utils.delete.agenda_item import DeleteAgendaItem
from services.minutes.utils.delete.attachment import UnlinkAttachment
from services.minutes.utils.delete.minutes import DeleteMeetingMinutes
from services.minutes.utils.delete.participant import DeleteParticipant
from services.minutes.utils.get.all import GetMeetingMinutesDetail
from services.minutes.utils.get.calendar_candidates import AttendanceCandidate, GetCalendarAttendanceCandidates
from services.minutes.utils.error_codes import MinutesErrorCode
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.minutes.utils.get.group_role import GetGroupRoleNames
from services.minutes.utils.get.list import ListMeetingMinutes
from services.minutes.utils.get.pending_witness import ListPendingWitnessMinutes, ListPendingWitnessMinutesAllGroups
from services.minutes.utils.get.tags import ListMeetingMinutesTags, LoadTagsByMinutesIds
from services.minutes.utils.get.trash import ListTrashedMeetingMinutes
from services.minutes.utils.get.versions import ListMeetingMinutesVersions
from services.minutes.utils.get.search_users import SearchGroupUsers
from services.minutes.utils.guards import ensure_minutes_not_archived
from services.minutes.utils.modify.agenda_item import ModifyAgendaItem
from services.minutes.utils.modify.archive import ArchiveMeetingMinutes, UnarchiveMeetingMinutes
from services.minutes.utils.modify.minutes import ModifyMeetingMinutes
from services.minutes.utils.modify.participant import ModifyParticipant
from services.minutes.utils.modify.tags import AddMeetingMinutesTags, RemoveMeetingMinutesTags
from services.minutes.utils.modify.trash_restore import RestoreDeletedMeetingMinutes
from services.minutes.utils.presence import UNSET, PresenceFromAttended, Unset
from services.minutes.utils.richtext.mentions import ExtractMentionsFromHtml
from services.minutes.utils.richtext.sanitize import SanitizeRichTextHtml
from services.notifiers import Notifiers
from services.palette.references import EnsureNoSelfReference
from services.post.post import PostServices


@dataclass
class _AgendaSnapshot:
    id: UUID
    sort_order: int
    title: str
    content_html: str | None
    presenter_id: UUID | None


@dataclass
class _ParticipantSnapshot:
    user_id: UUID | None
    display_name: str | None
    role: MeetingParticipantRole
    presence: MeetingParticipantPresence | None
    attendance_mode: MeetingParticipantAttendanceMode | None
    presence_note: str | None
    group_role_name: str | None


@dataclass
class EventParticipantSelection:
    """Egy naptáreseményből felvett résztvevő: ki, milyen szerepben, és (ha megadták)
    milyen mértékben / módon volt jelen. A `presence` hiányában a kötött esemény
    jelenléti jelöléséből töltődik elő."""
    user_id: UUID
    role: str | MeetingParticipantRole = MeetingParticipantRole.ATTENDEE
    presence: str | MeetingParticipantPresence | None = None
    attendance_mode: str | MeetingParticipantAttendanceMode | None = None
    presence_note: str | None = None


@dataclass
class _AttachmentSnapshot:
    file_id: UUID
    label: str | None


@dataclass
class WitnessCandidate:
    user_id: UUID
    username: str
    full_name: str | None
    participant_id: UUID | None
    participant_role: str | None


@dataclass
class WitnessIssue:
    participant_id: UUID
    code: MinutesErrorCode


@dataclass
class _MinutesSnapshot:
    subject: str
    meeting_date: datetime.datetime
    location: str | None
    calendar_event_id: UUID | None
    minute_taker_id: UUID | None
    agenda: list[_AgendaSnapshot]
    participants: list[_ParticipantSnapshot]
    attachments: list[_AttachmentSnapshot]
    tags: list[str]


class MeetingMinutesServices:
    @staticmethod
    def _canonical_enum_token(value: str) -> str:
        return "".join(char for char in value.upper() if char.isalnum())

    @classmethod
    def _parse_enum_value(cls, ip: str, raw_value: str, enum_cls: type[Enum], field_name: str) -> Enum:
        canonical_input = cls._canonical_enum_token(raw_value)
        for member in enum_cls:
            if (
                cls._canonical_enum_token(member.name) == canonical_input
                or cls._canonical_enum_token(str(member.value)) == canonical_input
            ):
                return member
        allowed_values = ", ".join(str(member.value) for member in enum_cls)
        raise ValidationError(
            ip=ip,
            message=f"Érvénytelen {field_name} érték. Megengedett értékek: {allowed_values}.",
            extra={"field": field_name, "raw_value": str(raw_value)},
        )

    @classmethod
    def _to_participant_role(cls, ip: str, role: str | MeetingParticipantRole) -> MeetingParticipantRole:
        if isinstance(role, MeetingParticipantRole):
            return role
        parsed = cls._parse_enum_value(ip=ip, raw_value=role, enum_cls=MeetingParticipantRole, field_name="role")
        return parsed  # type: ignore[return-value]

    @classmethod
    def _to_presence(
        cls, ip: str, presence: str | MeetingParticipantPresence | None,
    ) -> MeetingParticipantPresence | None:
        if presence is None or isinstance(presence, MeetingParticipantPresence):
            return presence
        parsed = cls._parse_enum_value(
            ip=ip, raw_value=presence, enum_cls=MeetingParticipantPresence, field_name="presence")
        return parsed  # type: ignore[return-value]

    @classmethod
    def _to_attendance_mode(
        cls, ip: str, attendance_mode: str | MeetingParticipantAttendanceMode | None,
    ) -> MeetingParticipantAttendanceMode | None:
        if attendance_mode is None or isinstance(attendance_mode, MeetingParticipantAttendanceMode):
            return attendance_mode
        parsed = cls._parse_enum_value(
            ip=ip, raw_value=attendance_mode, enum_cls=MeetingParticipantAttendanceMode,
            field_name="attendance_mode")
        return parsed  # type: ignore[return-value]

    @classmethod
    def _to_status(cls, ip: str, status: str | MeetingMinutesStatus) -> MeetingMinutesStatus:
        if isinstance(status, MeetingMinutesStatus):
            return status
        parsed = cls._parse_enum_value(ip=ip, raw_value=status, enum_cls=MeetingMinutesStatus, field_name="status")
        return parsed  # type: ignore[return-value]

    @staticmethod
    def _ensure_minutes_belongs_to_group(
        ip: str, minutes_id: UUID, group_id: UUID, writable: bool = False,
    ) -> None:
        """A jegyzőkönyv létezik (nincs kukában) és a csoporté. `writable=True`: az archivált
        (írásvédett) jegyzőkönyvet is elutasítja - a tartalmat/állapotot változtató műveleteknek."""
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_minutes = (
                        Session.query(
                            meeting_minutes_model.MeetingMinutes.id,
                            meeting_minutes_model.MeetingMinutes.archived_at,
                        )
                        .filter(
                            meeting_minutes_model.MeetingMinutes.id == minutes_id,
                            meeting_minutes_model.MeetingMinutes.group_id == group_id,
                            meeting_minutes_model.MeetingMinutes.deleted_at.is_(None),
                        )
                        .first()
                    )
                    if db_minutes is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A jegyzőkönyv nem található ebben a csoportban.",
                            extra={"minutes_id": str(minutes_id), "group_id": str(group_id)},
                        )
                    if writable:
                        ensure_minutes_not_archived(ip, minutes_id, db_minutes.archived_at)
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba a jegyzőkönyv-csoport kapcsolat ellenőrzésekor.",
                    extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "group_id": str(group_id), "error_message": str(exc)},
                )

    @staticmethod
    def _ensure_agenda_item_belongs_to_group(ip: str, agenda_item_id: UUID, group_id: UUID) -> None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_row = (
                        Session.query(meeting_agenda_item_model.MeetingAgendaItem.id)
                        .join(
                            meeting_minutes_model.MeetingMinutes,
                            meeting_minutes_model.MeetingMinutes.id
                            == meeting_agenda_item_model.MeetingAgendaItem.minutes_id,
                        )
                        .filter(
                            meeting_agenda_item_model.MeetingAgendaItem.id == agenda_item_id,
                            meeting_minutes_model.MeetingMinutes.group_id == group_id,
                            meeting_minutes_model.MeetingMinutes.deleted_at.is_(None),
                        )
                        .first()
                    )
                    if db_row is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A napirendi pont nem található ebben a csoportban.",
                            extra={"agenda_item_id": str(agenda_item_id), "group_id": str(group_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba a napirendi pont csoport-ellenőrzésekor.",
                    extra={"error_type": type(exc).__name__, "agenda_item_id": str(agenda_item_id), "group_id": str(group_id), "error_message": str(exc)},
                )

    @staticmethod
    def _ensure_participant_belongs_to_group(ip: str, participant_id: UUID, group_id: UUID) -> None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_row = (
                        Session.query(meeting_participant_model.MeetingParticipant.id)
                        .join(
                            meeting_minutes_model.MeetingMinutes,
                            meeting_minutes_model.MeetingMinutes.id
                            == meeting_participant_model.MeetingParticipant.minutes_id,
                        )
                        .filter(
                            meeting_participant_model.MeetingParticipant.id == participant_id,
                            meeting_minutes_model.MeetingMinutes.group_id == group_id,
                            meeting_minutes_model.MeetingMinutes.deleted_at.is_(None),
                        )
                        .first()
                    )
                    if db_row is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A résztvevő nem található ebben a csoportban.",
                            extra={"participant_id": str(participant_id), "group_id": str(group_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba a résztvevő csoport-ellenőrzésekor.",
                    extra={"error_type": type(exc).__name__, "participant_id": str(participant_id), "group_id": str(group_id), "error_message": str(exc)},
                )

    @staticmethod
    def _ensure_attachment_belongs_to_group(ip: str, attachment_id: UUID, group_id: UUID) -> None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_row = (
                        Session.query(meeting_attachment_model.MeetingAttachment.id)
                        .join(
                            meeting_minutes_model.MeetingMinutes,
                            meeting_minutes_model.MeetingMinutes.id
                            == meeting_attachment_model.MeetingAttachment.minutes_id,
                        )
                        .filter(
                            meeting_attachment_model.MeetingAttachment.id == attachment_id,
                            meeting_minutes_model.MeetingMinutes.group_id == group_id,
                            meeting_minutes_model.MeetingMinutes.deleted_at.is_(None),
                        )
                        .first()
                    )
                    if db_row is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A melléklet nem található ebben a csoportban.",
                            extra={"attachment_id": str(attachment_id), "group_id": str(group_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba a melléklet csoport-ellenőrzésekor.",
                    extra={"error_type": type(exc).__name__, "attachment_id": str(attachment_id), "group_id": str(group_id), "error_message": str(exc)},
                )

    # ------------------------------------------------------------------
    # Jegyzőkönyv fejléc
    # ------------------------------------------------------------------

    @classmethod
    def create(
        cls,
        ip: str,
        group_id: UUID,
        subject: str,
        meeting_date: datetime.datetime,
        actor_user_id: UUID | None,
        minute_taker_id: UUID,
        location: str | None = None,
        calendar_event_id: UUID | None = None,
    ) -> UUID:
        eligibility.EnsureMinuteTakerEligible(ip=ip, group_id=group_id, user_id=minute_taker_id)
        if calendar_event_id is not None:
            EnsureCalendarEventInGroup(ip=ip, event_id=calendar_event_id, group_id=group_id)
        return CreateMeetingMinutes(
            ip=ip,
            group_id=group_id,
            subject=subject,
            meeting_date=meeting_date,
            location=location,
            calendar_event_id=calendar_event_id,
            minute_taker_id=minute_taker_id,
            actor_user_id=actor_user_id,
        )

    @classmethod
    def modify(
        cls,
        ip: str,
        minutes_id: UUID,
        group_id: UUID,
        actor_user_id: UUID | None,
        subject: str | None = None,
        location: str | None = None,
        meeting_date: datetime.datetime | None = None,
        calendar_event_id: UUID | None = None,
        minute_taker_id: UUID | None = None,
    ) -> list[str] | None:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        if minute_taker_id is not None:
            eligibility.EnsureMinuteTakerEligible(ip=ip, group_id=group_id, user_id=minute_taker_id)
            cls.__ensure_not_a_witness(ip=ip, minutes_id=minutes_id, user_id=minute_taker_id)
        if calendar_event_id is not None:
            EnsureCalendarEventInGroup(ip=ip, event_id=calendar_event_id, group_id=group_id)
        return ModifyMeetingMinutes(
            ip=ip,
            minutes_id=minutes_id,
            actor_user_id=actor_user_id,
            subject=subject,
            location=location,
            meeting_date=meeting_date,
            calendar_event_id=calendar_event_id,
            minute_taker_id=minute_taker_id,
        )

    @classmethod
    def delete(cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> bool:
        """Soft delete: a jegyzőkönyv a kukába kerül és `MINUTES_TRASH_RETENTION_DAYS` napig visszaállítható."""
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        return DeleteMeetingMinutes(ip=ip, minutes_id=minutes_id, actor_user_id=actor_user_id)

    @classmethod
    def archive(cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> bool:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        return ArchiveMeetingMinutes(ip=ip, minutes_id=minutes_id, actor_user_id=actor_user_id)

    @classmethod
    def unarchive(cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> bool:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        return UnarchiveMeetingMinutes(ip=ip, minutes_id=minutes_id, actor_user_id=actor_user_id)

    @classmethod
    def list_trash(
        cls, ip: str, group_id: UUID, page_number: int = 1, load_number: int = 20,
    ) -> dict[str, Any]:
        return ListTrashedMeetingMinutes(
            ip=ip, group_id=group_id, retention_days=config.MINUTES_TRASH_RETENTION_DAYS,
            page_number=page_number, load_number=load_number)

    @classmethod
    def restore_deleted(cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> bool:
        """Kukába tett jegyzőkönyv visszaállítása (NEM azonos a `restore`-ral, ami verzió-visszaállítás)."""
        return RestoreDeletedMeetingMinutes(
            ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id,
            retention_days=config.MINUTES_TRASH_RETENTION_DAYS)

    @classmethod
    def add_tags(
        cls, ip: str, minutes_id: UUID, group_id: UUID, tags: list[str], actor_user_id: UUID | None,
    ) -> list[str]:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        return AddMeetingMinutesTags(
            ip=ip, minutes_id=minutes_id, group_id=group_id, tags=tags, actor_user_id=actor_user_id)

    @classmethod
    def remove_tags(
        cls, ip: str, minutes_id: UUID, group_id: UUID, tags: list[str], actor_user_id: UUID | None,
    ) -> list[str]:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        return RemoveMeetingMinutesTags(
            ip=ip, minutes_id=minutes_id, group_id=group_id, tags=tags, actor_user_id=actor_user_id)

    @classmethod
    def list_tags(cls, ip: str, group_id: UUID) -> list[dict[str, Any]]:
        return ListMeetingMinutesTags(ip=ip, group_id=group_id)

    @classmethod
    def get(
        cls, ip: str, minutes_id: UUID, group_id: UUID, viewer_user_id: UUID | None = None,
    ) -> MeetingMinutesDetailSchema:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        detail = GetMeetingMinutesDetail(ip=ip, minutes_id=minutes_id)
        detail = cls.__with_eligibility_flags(ip=ip, group_id=group_id, detail=detail)
        if viewer_user_id is None:
            return detail
        return detail.model_copy(update={
            "viewer": cls.__build_viewer(ip=ip, group_id=group_id, detail=detail, viewer_user_id=viewer_user_id),
        })

    @classmethod
    def __with_eligibility_flags(
        cls, ip: str, group_id: UUID, detail: MeetingMinutesDetailSchema,
    ) -> MeetingMinutesDetailSchema:
        """A hitelesítők (`participants[].is_eligible`) és a jegyzőkönyvvezető alkalmassága a Résztvevők
        panelen is látsszon, ne csak a lezárásnál derüljön ki."""
        witnesses = [
            (participant.id, participant.user_id) for participant in detail.participants
            if MeetingParticipantRole(participant.role) == MeetingParticipantRole.WITNESS
        ]
        update: dict[str, Any] = {}
        if witnesses:
            issue_by_participant = {
                issue.participant_id: issue.code for issue in cls.__witness_issues(
                    ip=ip, group_id=group_id, minute_taker_id=detail.minute_taker_id, witnesses=witnesses)
            }
            update["participants"] = [
                participant.model_copy(update={
                    "is_eligible": participant.id not in issue_by_participant,
                    "eligibility_issue": (
                        issue_by_participant[participant.id].value
                        if participant.id in issue_by_participant else None),
                })
                if participant.id in {witness_id for witness_id, _ in witnesses} else participant
                for participant in detail.participants
            ]
        if detail.minute_taker_id is not None:
            update["minute_taker_is_eligible"] = detail.minute_taker_id in eligibility.EligibleUserIds(
                ip=ip, group_id=group_id, user_ids=[detail.minute_taker_id],
                permissions=eligibility.MINUTE_TAKER_PERMISSIONS)
        return detail.model_copy(update=update) if update else detail

    @classmethod
    def list_pending_witness_minutes_all_groups(
        cls, ip: str, user_id: UUID, page_number: int = 1, load_number: int = 20,
    ) -> dict[str, Any]:
        return ListPendingWitnessMinutesAllGroups(
            ip=ip, user_id=user_id, page_number=page_number, load_number=load_number)

    @classmethod
    def list_minute_taker_candidates(
        cls, ip: str, group_id: UUID, minutes_id: UUID | None = None, query: str = "", limit: int = 20,
    ) -> list[tuple[UUID, str, str | None]]:
        """A jegyzőkönyvvezetőnek választható tagok. `minutes_id`-val a jegyzőkönyv jelenlegi hitelesítői
        kizárva (ők nem lehetnek egyben jegyzőkönyvvezetők); nélküle (létrehozó űrlap) csoport-szintű."""
        excluded: list[UUID] = []
        if minutes_id is not None:
            cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
            with SessionLocal() as Session:
                excluded = [
                    row.user_id for row in Session.query(meeting_participant_model.MeetingParticipant.user_id).filter(
                        meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                        meeting_participant_model.MeetingParticipant.role
                        == meeting_participant_model.MeetingParticipantRole.WITNESS,
                        meeting_participant_model.MeetingParticipant.user_id.is_not(None),
                    ).all()
                ]
        return eligibility.ListMinuteTakerCandidates(
            ip=ip, group_id=group_id, query=query, limit=limit, exclude_user_ids=excluded)

    @classmethod
    def __build_viewer(
        cls, ip: str, group_id: UUID, detail: MeetingMinutesDetailSchema, viewer_user_id: UUID,
    ) -> MinutesViewerSchema:
        witness = next(
            (
                participant for participant in detail.participants
                if participant.user_id == viewer_user_id
                and MeetingParticipantRole(participant.role) == MeetingParticipantRole.WITNESS
            ),
            None,
        )
        if witness is None:
            return MinutesViewerSchema(is_witness=False, can_vote=False)
        can_vote = (
            MeetingMinutesStatus(detail.status) == MeetingMinutesStatus.PENDING_APPROVAL
            and eligibility.UserHasGroupPermissions(
                ip=ip, group_id=group_id, user_id=viewer_user_id, permissions=("group.minutes.approve",))
        )
        return MinutesViewerSchema(
            is_witness=True, can_vote=can_vote, my_approval_status=witness.approval_status)

    @classmethod
    def list_pending_witness_minutes(
        cls, ip: str, group_id: UUID, user_id: UUID, page_number: int = 1, load_number: int = 20,
    ) -> dict[str, Any]:
        return ListPendingWitnessMinutes(
            ip=ip, group_id=group_id, user_id=user_id, page_number=page_number, load_number=load_number)

    @classmethod
    def list_minutes(
        cls,
        ip: str,
        group_id: UUID,
        page_number: int = 1,
        load_number: int = 20,
        status: str | MeetingMinutesStatus | None = None,
        date_from: datetime.datetime | None = None,
        date_to: datetime.datetime | None = None,
        tag: str | None = None,
        archived: bool | None = False,
        calendar_event_id: UUID | None = None,
    ) -> dict[str, Any]:
        _status = cls._to_status(ip=ip, status=status) if status is not None else None
        return ListMeetingMinutes(
            ip=ip,
            group_id=group_id,
            page_number=page_number,
            load_number=load_number,
            status=_status,
            date_from=date_from,
            date_to=date_to,
            tag=tag,
            archived=archived,
            calendar_event_id=calendar_event_id,
        )

    @classmethod
    def list_versions(cls, ip: str, minutes_id: UUID, group_id: UUID) -> list[MeetingMinutesSchema]:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        return ListMeetingMinutesVersions(ip=ip, minutes_id=minutes_id, group_id=group_id)

    # ------------------------------------------------------------------
    # Napirendi pontok
    # ------------------------------------------------------------------

    @classmethod
    def add_agenda_item(
        cls,
        ip: str,
        minutes_id: UUID,
        group_id: UUID,
        sort_order: int,
        title: str,
        actor_user_id: UUID | None,
        content_html: str | None = None,
        presenter_id: UUID | None = None,
    ) -> UUID:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        sanitized_content = SanitizeRichTextHtml(content_html)
        # Egy jegyzőkönyv másik jegyzőkönyvre hivatkozhat, önmagára nem.
        EnsureNoSelfReference(sanitized_content, "minutes", minutes_id, ip=ip)
        agenda_item_id = CreateAgendaItem(
            ip=ip,
            minutes_id=minutes_id,
            sort_order=sort_order,
            title=title,
            content_html=sanitized_content,
            presenter_id=presenter_id,
            actor_user_id=actor_user_id,
        )
        mentioned_user_ids = ExtractMentionsFromHtml(sanitized_content)
        if actor_user_id is not None:
            mentioned_user_ids.discard(actor_user_id)
        if mentioned_user_ids:
            cls.__send_mention_notification(
                ip=ip, group_id=group_id, mentioned_user_ids=list(mentioned_user_ids),
                minutes_id=minutes_id, agenda_item_title=title)
        return agenda_item_id

    @classmethod
    def modify_agenda_item(
        cls,
        ip: str,
        agenda_item_id: UUID,
        group_id: UUID,
        actor_user_id: UUID | None,
        sort_order: int | None = None,
        title: str | None = None,
        content_html: str | None = None,
        presenter_id: UUID | None = None,
    ) -> list[str] | None:
        cls._ensure_agenda_item_belongs_to_group(ip=ip, agenda_item_id=agenda_item_id, group_id=group_id)
        old_content, minutes_id, current_title = cls.__load_agenda_item_snapshot(
            ip=ip, agenda_item_id=agenda_item_id)

        sanitized_content = SanitizeRichTextHtml(content_html) if content_html is not None else None
        # Egy jegyzőkönyv másik jegyzőkönyvre hivatkozhat, önmagára nem.
        EnsureNoSelfReference(sanitized_content, "minutes", minutes_id, ip=ip)

        changes = ModifyAgendaItem(
            ip=ip,
            agenda_item_id=agenda_item_id,
            actor_user_id=actor_user_id,
            sort_order=sort_order,
            title=title,
            content_html=sanitized_content,
            presenter_id=presenter_id,
        )

        if changes and "content_html" in changes:
            old_mentions = ExtractMentionsFromHtml(old_content)
            new_mentions = ExtractMentionsFromHtml(sanitized_content)
            added_mentions = new_mentions - old_mentions
            if actor_user_id is not None:
                added_mentions.discard(actor_user_id)
            if added_mentions:
                cls.__send_mention_notification(
                    ip=ip, group_id=group_id, mentioned_user_ids=list(added_mentions),
                    minutes_id=minutes_id, agenda_item_title=title or current_title)
        return changes

    @classmethod
    def delete_agenda_item(cls, ip: str, agenda_item_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> bool:
        cls._ensure_agenda_item_belongs_to_group(ip=ip, agenda_item_id=agenda_item_id, group_id=group_id)
        return DeleteAgendaItem(ip=ip, agenda_item_id=agenda_item_id, actor_user_id=actor_user_id)

    # ------------------------------------------------------------------
    # Résztvevők
    # ------------------------------------------------------------------

    @classmethod
    def add_participant(
        cls,
        ip: str,
        minutes_id: UUID,
        group_id: UUID,
        role: str | MeetingParticipantRole,
        actor_user_id: UUID | None,
        user_id: UUID | None = None,
        display_name: str | None = None,
        presence: str | MeetingParticipantPresence | None = None,
        attendance_mode: str | MeetingParticipantAttendanceMode | None = None,
        presence_note: str | None = None,
    ) -> UUID:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        _role = cls._to_participant_role(ip=ip, role=role)
        _presence = cls._to_presence(ip=ip, presence=presence)
        _attendance_mode = cls._to_attendance_mode(ip=ip, attendance_mode=attendance_mode)
        cls.ensure_participant_allowed(
            ip=ip, group_id=group_id, role=_role, user_id=user_id,
            minute_taker_id=cls.__get_minute_taker_id(minutes_id))
        group_role_name = None
        if user_id is not None:
            group_role_name = cls.__get_group_role_names(ip, group_id, [user_id]).get(user_id)
        return CreateParticipant(
            ip=ip,
            minutes_id=minutes_id,
            role=_role,
            actor_user_id=actor_user_id,
            user_id=user_id,
            display_name=display_name,
            presence=_presence,
            attendance_mode=_attendance_mode,
            presence_note=presence_note,
            group_role_name=group_role_name,
        )

    @staticmethod
    def __get_group_role_names(ip: str, group_id: UUID, user_ids: list[UUID]) -> dict[UUID, str]:
        try:
            with SessionLocal() as Session:
                return GetGroupRoleNames(Session, group_id, user_ids)
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Hiba a csoport szerepkörök lekérdezésekor.",
                extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})

    @classmethod
    def ensure_participant_allowed(
        cls, ip: str, group_id: UUID, role: str | MeetingParticipantRole, user_id: UUID | None,
        minute_taker_id: UUID | None,
    ) -> None:
        """Résztvevő-szabályok egy helyen (REST, MCP és import is ezt hívja): hitelesítő (WITNESS)
        csak alkalmas, regisztrált csoporttag lehet, és nem lehet egyben a jegyzőkönyvvezető."""
        if cls._to_participant_role(ip=ip, role=role) == MeetingParticipantRole.WITNESS:
            eligibility.EnsureWitnessEligible(
                ip=ip, group_id=group_id, user_id=user_id, minute_taker_id=minute_taker_id)

    @classmethod
    def modify_participant(
        cls,
        ip: str,
        participant_id: UUID,
        group_id: UUID,
        actor_user_id: UUID | None,
        role: str | MeetingParticipantRole | None = None,
        display_name: str | None = None,
        presence: str | None = None,
        attendance_mode: str | None = None,
        presence_note: str | None = None,
    ) -> list[str] | None:
        """A jelenléti mezőknél `None` = nem változik, üres string = törlés."""
        cls._ensure_participant_belongs_to_group(ip=ip, participant_id=participant_id, group_id=group_id)
        _presence: MeetingParticipantPresence | None | Unset = (
            UNSET if presence is None else cls._to_presence(ip=ip, presence=presence or None))
        _attendance_mode: MeetingParticipantAttendanceMode | None | Unset = (
            UNSET if attendance_mode is None
            else cls._to_attendance_mode(ip=ip, attendance_mode=attendance_mode or None))
        _presence_note: str | None | Unset = UNSET if presence_note is None else presence_note
        _role = cls._to_participant_role(ip=ip, role=role) if role is not None else None
        if _role == MeetingParticipantRole.WITNESS:
            participant_user_id, participant_minutes_id = cls.__get_participant_identity(ip, participant_id)
            cls.ensure_participant_allowed(
                ip=ip, group_id=group_id, role=_role, user_id=participant_user_id,
                minute_taker_id=cls.__get_minute_taker_id(participant_minutes_id))
        return ModifyParticipant(
            ip=ip,
            participant_id=participant_id,
            actor_user_id=actor_user_id,
            role=_role,
            display_name=display_name,
            presence=_presence,
            attendance_mode=_attendance_mode,
            presence_note=_presence_note,
        )

    @classmethod
    def remove_participant(cls, ip: str, participant_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> bool:
        cls._ensure_participant_belongs_to_group(ip=ip, participant_id=participant_id, group_id=group_id)
        return DeleteParticipant(ip=ip, participant_id=participant_id, actor_user_id=actor_user_id)

    # ------------------------------------------------------------------
    # Mellékletek
    # ------------------------------------------------------------------

    @classmethod
    def link_attachment(
        cls,
        ip: str,
        minutes_id: UUID,
        group_id: UUID,
        file_id: UUID,
        actor_user_id: UUID | None,
        label: str | None = None,
        content_hash: str | None = None,
    ) -> UUID:
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        return LinkAttachment(
            ip=ip, minutes_id=minutes_id, file_id=file_id, actor_user_id=actor_user_id, label=label,
            content_hash=content_hash)

    @classmethod
    def find_export_file(cls, ip: str, minutes_id: UUID, group_id: UUID, content_hash: str) -> UUID | None:
        """A jegyzőkönyvhöz csatolt, azonos tartalmú (lenyomatú) exportált PDF fájlja, ha még él.

        A kukába tett (`Files.deleted_at`) fájl nem számít találatnak - ilyenkor új export készül."""
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        with SessionLocal() as Session:
            row = (
                Session.query(meeting_attachment_model.MeetingAttachment.file_id)
                .join(Files, Files.id == meeting_attachment_model.MeetingAttachment.file_id)
                .filter(
                    meeting_attachment_model.MeetingAttachment.minutes_id == minutes_id,
                    meeting_attachment_model.MeetingAttachment.content_hash == content_hash,
                    Files.deleted_at.is_(None),
                )
                .order_by(meeting_attachment_model.MeetingAttachment.created_at.asc())
                .first()
            )
            return row[0] if row is not None else None

    @classmethod
    def unlink_attachment(cls, ip: str, attachment_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> bool:
        cls._ensure_attachment_belongs_to_group(ip=ip, attachment_id=attachment_id, group_id=group_id)
        return UnlinkAttachment(ip=ip, attachment_id=attachment_id, actor_user_id=actor_user_id)

    # ------------------------------------------------------------------
    # Állapotgép: lezárás, hitelesítés, revideálás
    # ------------------------------------------------------------------

    @classmethod
    def finalize(cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> MeetingMinutesSchema:
        """DRAFT -> PENDING_APPROVAL. Kell jegyzőkönyvvezető és legalább egy WITNESS résztvevő,
        és mindegyikük a lezáráskor is alkalmas (a jogosultságok a felvétel óta változhattak)."""
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id, writable=True)
        cls.__ensure_ready_for_review(ip=ip, minutes_id=minutes_id, group_id=group_id)
        with SessionLocal() as Session:
            with Session.begin():
                db_minutes = Session.query(meeting_minutes_model.MeetingMinutes).filter(
                    meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
                if db_minutes is None:
                    raise RecordNotFoundError(
                        ip=ip, extra={"minutes_id": str(minutes_id)}, message="A jegyzőkönyv nem található.")
                if db_minutes.status != MeetingMinutesStatus.DRAFT:
                    raise ValidationError(
                        ip=ip, extra={"minutes_id": str(minutes_id)},
                        message=(
                            f"A jegyzőkönyv csak piszkozat állapotból zárható "
                            f"le véleményezésre, jelenlegi állapot: '{db_minutes.status.value}'."
                        ),
                    )
                witnesses = Session.query(meeting_participant_model.MeetingParticipant).filter(
                    meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                    meeting_participant_model.MeetingParticipant.role
                    == meeting_participant_model.MeetingParticipantRole.WITNESS,
                ).all()
                if not witnesses:
                    raise ValidationError(
                        ip=ip, extra={"minutes_id": str(minutes_id)},
                        message=(
                            "Legalább egy hitelesítő (WITNESS) "
                            "résztvevő szükséges a lezáráshoz."
                        ),
                        client_message=MinutesErrorCode.WITNESS_REQUIRED,
                    )
                for witness in witnesses:
                    witness.approval_status = meeting_participant_model.MeetingParticipantApprovalStatus.PENDING
                    witness.approved_at = None
                db_minutes.status = MeetingMinutesStatus.PENDING_APPROVAL
                db_minutes.rejection_reason = None
                db_minutes.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                Session.add(meeting_minutes_history_model.MeetingMinutesHistory(
                    minutes_id=minutes_id, group_id=db_minutes.group_id, user_id=actor_user_id,
                    action_type=meeting_minutes_history_model.MeetingMinutesHistoryActionType.FINALIZED,
                    old_value=None, new_value=None,
                ))
                Session.flush()
                witness_user_ids = [w.user_id for w in witnesses if w.user_id is not None]
                subject = db_minutes.subject
                meeting_date_str = db_minutes.meeting_date.strftime("%Y.%m.%d %H:%M")
                schema = MeetingMinutesSchema.model_validate(db_minutes)
        cls.__send_finalized_notification(
            ip=ip, group_id=group_id, witness_user_ids=witness_user_ids,
            subject=subject, meeting_date_str=meeting_date_str,
            minutes_id=minutes_id, actor_user_id=actor_user_id)
        return schema

    @classmethod
    def cast_witness_vote(
        cls,
        ip: str,
        minutes_id: UUID,
        group_id: UUID,
        actor_user_id: UUID,
        decision: Literal["APPROVE", "REJECT"],
        reason: str | None = None,
    ) -> MeetingMinutesSchema:
        """Egy WITNESS résztvevő jóváhagyása/elutasítása PENDING_APPROVAL állapotban.

        A `@RequiredGroupPermissions("group.minutes.approve")` a route szintjén csak
        azt ellenőrzi, hogy a hívó szerepköre rendelkezik a jogosultsággal - itt,
        a service rétegben történik a rekord-szintű ellenőrzés, hogy a hívó
        ténylegesen fel van-e véve WITNESS-ként erre a konkrét jegyzőkönyvre
        (a `PostServices._check_modify_permission` mintájára).
        """
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        with SessionLocal() as Session:
            with Session.begin():
                db_minutes = Session.query(meeting_minutes_model.MeetingMinutes).filter(
                    meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
                if db_minutes is None:
                    raise RecordNotFoundError(
                        ip=ip, extra={"minutes_id": str(minutes_id)}, message="A jegyzőkönyv nem található.")
                if db_minutes.status != MeetingMinutesStatus.PENDING_APPROVAL:
                    raise ValidationError(
                        ip=ip, extra={"minutes_id": str(minutes_id)},
                        message=(
                            f"Hitelesítői szavazat csak PENDING_APPROVAL "
                            f"állapotban adható, jelenlegi állapot: '{db_minutes.status.value}'."
                        ),
                    )

                db_participant = Session.query(meeting_participant_model.MeetingParticipant).filter(
                    meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                    meeting_participant_model.MeetingParticipant.user_id == actor_user_id,
                    meeting_participant_model.MeetingParticipant.role
                    == meeting_participant_model.MeetingParticipantRole.WITNESS,
                ).first()
                if db_participant is None:
                    raise PermissionDeniedError(
                        ip=ip, extra={"minutes_id": str(minutes_id), "actor_user_id": str(actor_user_id)},
                        message=(
                            "Nincs hitelesítői "
                            "(WITNESS) jogosultsága ehhez a jegyzőkönyvhöz."
                        ),
                    )

                all_witnesses = Session.query(meeting_participant_model.MeetingParticipant).filter(
                    meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                    meeting_participant_model.MeetingParticipant.role
                    == meeting_participant_model.MeetingParticipantRole.WITNESS,
                ).all()

                became_approved = False
                if decision == "REJECT":
                    db_participant.approval_status = (
                        meeting_participant_model.MeetingParticipantApprovalStatus.REJECTED)
                    db_participant.approved_at = datetime.datetime.now(config.Timezone_OBJ)
                    for witness in all_witnesses:
                        witness.approval_status = meeting_participant_model.MeetingParticipantApprovalStatus.PENDING
                        witness.approved_at = None
                    db_minutes.status = MeetingMinutesStatus.DRAFT
                    db_minutes.rejection_reason = reason
                    Session.add(meeting_minutes_history_model.MeetingMinutesHistory(
                        minutes_id=minutes_id, group_id=db_minutes.group_id, user_id=actor_user_id,
                        action_type=meeting_minutes_history_model.MeetingMinutesHistoryActionType.WITNESS_REJECTED,
                        old_value=None, new_value=reason,
                    ))
                else:
                    db_participant.approval_status = (
                        meeting_participant_model.MeetingParticipantApprovalStatus.APPROVED)
                    db_participant.approved_at = datetime.datetime.now(config.Timezone_OBJ)
                    Session.add(meeting_minutes_history_model.MeetingMinutesHistory(
                        minutes_id=minutes_id, group_id=db_minutes.group_id, user_id=actor_user_id,
                        action_type=meeting_minutes_history_model.MeetingMinutesHistoryActionType.WITNESS_APPROVED,
                        old_value=None, new_value=None,
                    ))
                    if all(
                        witness.approval_status == meeting_participant_model.MeetingParticipantApprovalStatus.APPROVED
                        for witness in all_witnesses
                    ):
                        db_minutes.status = MeetingMinutesStatus.APPROVED
                        became_approved = True
                        Session.add(meeting_minutes_history_model.MeetingMinutesHistory(
                            minutes_id=minutes_id, group_id=db_minutes.group_id, user_id=actor_user_id,
                            action_type=meeting_minutes_history_model.MeetingMinutesHistoryActionType.APPROVED,
                            old_value=None, new_value=None,
                        ))

                db_minutes.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                Session.flush()
                minute_taker_id = db_minutes.minute_taker_id
                subject = db_minutes.subject
                schema = MeetingMinutesSchema.model_validate(db_minutes)

        if decision == "REJECT":
            cls.__send_rejected_notification(
                ip=ip, group_id=group_id, minute_taker_id=minute_taker_id,
                subject=subject, reason=reason or "", minutes_id=minutes_id, actor_user_id=actor_user_id)
        elif became_approved:
            cls.__send_approved_notification(
                ip=ip, group_id=group_id, minute_taker_id=minute_taker_id, subject=subject,
                minutes_id=minutes_id, actor_user_id=actor_user_id)
            cls.__create_approved_post(ip=ip, group_id=group_id, actor_user_id=actor_user_id, subject=subject)
        return schema

    @classmethod
    def recall(
        cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None, notify: bool = True,
    ) -> MeetingMinutesSchema:
        """PENDING_APPROVAL -> DRAFT: a lezárás visszavonása.

        Kiút, ha a hitelesítés elakad (pl. egy hitelesítő időközben elvesztette a jogosultságát):
        DRAFT-ban már cserélhetők a hitelesítők. Minden hitelesítő PENDING-re áll vissza.
        `notify`: a regisztrált hitelesítők (a hívó kivételével) értesítést kapnak, hogy a szavazatuk
        elvesztette a hatályát - különben csak találgatnának."""
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        with SessionLocal() as Session:
            with Session.begin():
                db_minutes = Session.query(meeting_minutes_model.MeetingMinutes).filter(
                    meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
                if db_minutes is None:
                    raise RecordNotFoundError(
                        ip=ip, extra={"minutes_id": str(minutes_id)}, message="A jegyzőkönyv nem található.")
                if db_minutes.status != MeetingMinutesStatus.PENDING_APPROVAL:
                    raise ValidationError(
                        ip=ip, extra={"minutes_id": str(minutes_id)},
                        message=(
                            f"Csak hitelesítésre váró (PENDING_APPROVAL) "
                            f"jegyzőkönyv lezárása vonható vissza, jelenlegi állapot: '{db_minutes.status.value}'."
                        ),
                        client_message=MinutesErrorCode.RECALL_INVALID_STATE,
                    )
                witnesses = Session.query(meeting_participant_model.MeetingParticipant).filter(
                    meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                    meeting_participant_model.MeetingParticipant.role
                    == meeting_participant_model.MeetingParticipantRole.WITNESS,
                ).all()
                for witness in witnesses:
                    witness.approval_status = meeting_participant_model.MeetingParticipantApprovalStatus.PENDING
                    witness.approved_at = None
                db_minutes.status = MeetingMinutesStatus.DRAFT
                db_minutes.rejection_reason = None
                db_minutes.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                Session.add(meeting_minutes_history_model.MeetingMinutesHistory(
                    minutes_id=minutes_id, group_id=db_minutes.group_id, user_id=actor_user_id,
                    action_type=meeting_minutes_history_model.MeetingMinutesHistoryActionType.RECALLED,
                    old_value=None, new_value=None,
                ))
                Session.flush()
                schema = MeetingMinutesSchema.model_validate(db_minutes)
                subject = db_minutes.subject
                receiver_user_ids = [
                    witness.user_id for witness in witnesses
                    if witness.user_id is not None and witness.user_id != actor_user_id
                ]
        if notify:
            cls.__send_recalled_notification(
                ip=ip, group_id=group_id, witness_user_ids=receiver_user_ids, subject=subject,
                minutes_id=minutes_id, actor_user_id=actor_user_id)
        return schema

    @classmethod
    def list_witness_candidates(
        cls, ip: str, group_id: UUID, minutes_id: UUID | None = None, query: str = "", limit: int = 20,
    ) -> list[WitnessCandidate]:
        """A hitelesítőnek felvehető csoporttagok. `minutes_id`-val a jegyzőkönyvvezető kizárva, és ha valaki
        már résztvevő, a `participant_id`-ja is jön (ilyenkor `participant/modify`-jal kell WITNESS-re állítani);
        nélküle (import review-lépés, még nincs jegyzőkönyv) csoport-szintű lista résztvevő-jelzők nélkül."""
        existing: dict[UUID | None, tuple[UUID, str]] = {}
        exclude_user_id: UUID | None = None
        if minutes_id is not None:
            cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
            exclude_user_id = cls.__get_minute_taker_id(minutes_id)
            with SessionLocal() as Session:
                existing = {
                    participant.user_id: (participant.id, participant.role.value)
                    for participant in Session.query(meeting_participant_model.MeetingParticipant).filter(
                        meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                        meeting_participant_model.MeetingParticipant.user_id.is_not(None),
                    ).all()
                }
        rows = eligibility.ListWitnessCandidates(
            ip=ip, group_id=group_id, query=query, limit=limit, exclude_user_id=exclude_user_id)
        return [
            WitnessCandidate(
                user_id=user_id, username=username, full_name=full_name,
                participant_id=existing[user_id][0] if user_id in existing else None,
                participant_role=existing[user_id][1] if user_id in existing else None,
            )
            for user_id, username, full_name in rows
        ]

    @staticmethod
    def __witness_issues(
        ip: str, group_id: UUID, minute_taker_id: UUID | None, witnesses: list[tuple[UUID, UUID | None]],
    ) -> list[WitnessIssue]:
        """Melyik hitelesítő nem alkalmas, és miért. EGYETLEN forrás a `finalize`, a `get` és a
        `revise`/`restore` figyelmeztetései számára (egy batch lekérdezés az összes hitelesítőre)."""
        eligible = eligibility.EligibleUserIds(
            ip=ip, group_id=group_id,
            user_ids=[user_id for _, user_id in witnesses if user_id is not None],
            permissions=eligibility.WITNESS_PERMISSIONS)
        issues: list[WitnessIssue] = []
        for participant_id, user_id in witnesses:
            if user_id is None:
                issues.append(WitnessIssue(participant_id, MinutesErrorCode.WITNESS_REQUIRES_USER))
            elif minute_taker_id is not None and user_id == minute_taker_id:
                issues.append(WitnessIssue(participant_id, MinutesErrorCode.WITNESS_IS_MINUTE_TAKER))
            elif user_id not in eligible:
                issues.append(WitnessIssue(participant_id, MinutesErrorCode.WITNESS_NOT_ELIGIBLE))
        return issues

    @classmethod
    def list_witness_issues(cls, ip: str, minutes_id: UUID, group_id: UUID) -> list[WitnessIssue]:
        """Egy jegyzőkönyv alkalmatlan hitelesítői (pl. a `revise`/`restore` által másoltak között)."""
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        with SessionLocal() as Session:
            minute_taker_id = Session.query(meeting_minutes_model.MeetingMinutes.minute_taker_id).filter(
                meeting_minutes_model.MeetingMinutes.id == minutes_id).scalar()
            witnesses = [
                (row.id, row.user_id)
                for row in Session.query(
                    meeting_participant_model.MeetingParticipant.id,
                    meeting_participant_model.MeetingParticipant.user_id,
                ).filter(
                    meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                    meeting_participant_model.MeetingParticipant.role
                    == meeting_participant_model.MeetingParticipantRole.WITNESS,
                ).all()
            ]
        return cls.__witness_issues(
            ip=ip, group_id=group_id, minute_taker_id=minute_taker_id, witnesses=witnesses)

    @staticmethod
    def __get_minute_taker_id(minutes_id: UUID) -> UUID | None:
        with SessionLocal() as Session:
            row = Session.query(meeting_minutes_model.MeetingMinutes.minute_taker_id).filter(
                meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
            return row[0] if row is not None else None

    @staticmethod
    def __get_participant_identity(ip: str, participant_id: UUID) -> tuple[UUID | None, UUID]:
        with SessionLocal() as Session:
            row = Session.query(
                meeting_participant_model.MeetingParticipant.user_id,
                meeting_participant_model.MeetingParticipant.minutes_id,
            ).filter(meeting_participant_model.MeetingParticipant.id == participant_id).first()
            if row is None:
                raise RecordNotFoundError(
                    ip=ip, extra={"participant_id": str(participant_id)}, message="A résztvevő nem található.")
            return row[0], row[1]

    @staticmethod
    def __ensure_not_a_witness(ip: str, minutes_id: UUID, user_id: UUID) -> None:
        with SessionLocal() as Session:
            is_witness = Session.query(meeting_participant_model.MeetingParticipant.id).filter(
                meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                meeting_participant_model.MeetingParticipant.user_id == user_id,
                meeting_participant_model.MeetingParticipant.role
                == meeting_participant_model.MeetingParticipantRole.WITNESS,
            ).first() is not None
        if is_witness:
            raise ValidationError(
                ip=ip, extra={"minutes_id": str(minutes_id), "user_id": str(user_id)},
                message="A hitelesítő nem lehet egyben jegyzőkönyvvezető.",
                client_message=MinutesErrorCode.MINUTE_TAKER_IS_WITNESS,
            )

    @classmethod
    def __ensure_ready_for_review(cls, ip: str, minutes_id: UUID, group_id: UUID) -> None:
        """A lezárás előfeltételei. Nem DRAFT állapotnál nem dob: azt a `finalize` tranzakciója jelzi pontosan.

        A hitelesítő-hibáknál az ÖSSZES érintett hitelesítőt visszaadja (`detail.issues`), nem csak az elsőt,
        hogy a frontend pontosan meg tudja jelölni őket."""
        with SessionLocal() as Session:
            db_minutes = Session.query(meeting_minutes_model.MeetingMinutes).filter(
                meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
            if db_minutes is None or db_minutes.status != MeetingMinutesStatus.DRAFT:
                return
            minute_taker_id = db_minutes.minute_taker_id
            witnesses = [
                (participant.id, participant.user_id)
                for participant in Session.query(meeting_participant_model.MeetingParticipant).filter(
                    meeting_participant_model.MeetingParticipant.minutes_id == minutes_id,
                    meeting_participant_model.MeetingParticipant.role
                    == meeting_participant_model.MeetingParticipantRole.WITNESS,
                ).all()
            ]
        eligibility.EnsureMinuteTakerEligible(ip=ip, group_id=group_id, user_id=minute_taker_id)
        if not witnesses:
            raise ValidationError(
                ip=ip, extra={"minutes_id": str(minutes_id)},
                message="Legalább egy hitelesítő (WITNESS) résztvevő szükséges a lezáráshoz.",
                client_message=MinutesErrorCode.WITNESS_REQUIRED,
            )
        issues = cls.__witness_issues(
            ip=ip, group_id=group_id, minute_taker_id=minute_taker_id, witnesses=witnesses)
        if issues:
            cover = MeetingMinutesIDCorver()
            raise ValidationError(
                ip=ip, extra={"minutes_id": str(minutes_id)},
                message=(
                    f"A lezárás előtt {len(issues)} hitelesítő nem alkalmas: "
                    + ", ".join(issue.code.value for issue in issues)
                ),
                client_message={
                    "code": issues[0].code.value,
                    "issues": [
                        {"participant_id": cover.encode(issue.participant_id), "code": issue.code.value}
                        for issue in issues
                    ],
                },
            )

    @classmethod
    def revise(cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> UUID:
        """APPROVED jegyzőkönyv új verzióba másolása (a régi ARCHIVED lesz).

        A `CloseSprint` több-tranzakciós mintáját követi: (1) egy tranzakcióban
        pillanatkép a régi sorról + gyerekeiről, (2) azon kívül a meglévő
        create-utility-k újrafelhasználásával felépül az új DRAFT verzió, majd
        (3) egy záró tranzakcióban a régi sor ARCHIVED lesz.
        """
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id, writable=True)

        with SessionLocal() as Session:
            with Session.begin():
                old_minutes = Session.query(meeting_minutes_model.MeetingMinutes).filter(
                    meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
                if old_minutes is None:
                    raise RecordNotFoundError(
                        ip=ip, extra={"minutes_id": str(minutes_id)}, message="A jegyzőkönyv nem található.")
                if old_minutes.status != MeetingMinutesStatus.APPROVED:
                    raise ValidationError(
                        ip=ip, extra={"minutes_id": str(minutes_id)},
                        message=(
                            f"Csak jóváhagyott (APPROVED) jegyzőkönyvből "
                            f"készíthető új verzió, jelenlegi állapot: '{old_minutes.status.value}'."
                        ),
                    )
                root_minutes_id = old_minutes.root_minutes_id or old_minutes.id
                new_version = old_minutes.version + 1
                snapshot = cls.__load_snapshot(Session, old_minutes)

        new_minutes_id = cls.__create_version_from_snapshot(
            ip=ip, group_id=group_id, snapshot=snapshot, actor_user_id=actor_user_id,
            root_minutes_id=root_minutes_id, version=new_version,
        )

        with SessionLocal() as Session:
            with Session.begin():
                cls.__archive_for_revision(
                    Session, minutes_id=minutes_id, group_id=group_id,
                    actor_user_id=actor_user_id, new_minutes_id=new_minutes_id)
                Session.add(meeting_minutes_history_model.MeetingMinutesHistory(
                    minutes_id=new_minutes_id, group_id=group_id, user_id=actor_user_id,
                    action_type=meeting_minutes_history_model.MeetingMinutesHistoryActionType.REVISED,
                    old_value=str(minutes_id), new_value=None,
                ))
        return new_minutes_id

    @classmethod
    def restore(cls, ip: str, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None) -> UUID:
        """Egy ARCHIVED verzió tartalmából új DRAFT verzió készítése.

        A visszaállítás sosem ír felül semmit: a forrásverzió (jogi rekord) érintetlen
        marad, az új sor `max(version) + 1` verziószámot kap ugyanazon a
        `root_minutes_id`-n, és újra végig kell mennie a finalize/jóváhagyás folyamaton.
        Ha a láncnak van jelenleg APPROVED verziója, az a `revise`-zal azonos módon
        ARCHIVED lesz; ha DRAFT/PENDING_APPROVAL verziója van, a visszaállítás
        elutasításra kerül (két párhuzamos, nyitott verzió nem jöhet létre).
        """
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id, writable=True)

        versions = ListMeetingMinutesVersions(ip=ip, minutes_id=minutes_id, group_id=group_id)
        source = next((version for version in versions if version.id == minutes_id), None)
        if source is None:
            raise RecordNotFoundError(ip=ip, extra={"minutes_id": str(minutes_id)}, message="A jegyzőkönyv nem található.")
        # A séma `use_enum_values=True`-val épül, ezért a `status` futásidőben str;
        # az enum-konverzió mindkét alakot (str/enum) egységesen kezeli.
        source_status = MeetingMinutesStatus(source.status)
        if source_status != MeetingMinutesStatus.ARCHIVED:
            raise ValidationError(
                ip=ip, extra={"minutes_id": str(minutes_id)},
                message=(
                    f"Csak archivált (ARCHIVED) verzióból állítható vissza, "
                    f"jelenlegi állapot: '{source_status.value}'."
                ),
                client_message=MinutesErrorCode.RESTORE_NOT_ARCHIVED,
            )
        in_progress_statuses = {MeetingMinutesStatus.DRAFT, MeetingMinutesStatus.PENDING_APPROVAL}
        if any(MeetingMinutesStatus(version.status) in in_progress_statuses for version in versions):
            raise ValidationError(
                ip=ip, extra={"minutes_id": str(minutes_id)},
                message=(
                    "A jegyzőkönyvnek van folyamatban lévő (DRAFT/PENDING_APPROVAL) "
                    "verziója; a visszaállítás előtt fejezd be vagy töröld azt."
                ),
                client_message=MinutesErrorCode.RESTORE_VERSION_IN_PROGRESS,
            )
        approved_version_ids = [
            version.id for version in versions
            if MeetingMinutesStatus(version.status) == MeetingMinutesStatus.APPROVED]
        root_minutes_id = source.root_minutes_id or source.id
        new_version = max(version.version for version in versions) + 1

        with SessionLocal() as Session:
            with Session.begin():
                source_row = Session.query(meeting_minutes_model.MeetingMinutes).filter(
                    meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
                if source_row is None:
                    raise RecordNotFoundError(
                        ip=ip, extra={"minutes_id": str(minutes_id)}, message="A jegyzőkönyv nem található.")
                snapshot = cls.__load_snapshot(Session, source_row)

        new_minutes_id = cls.__create_version_from_snapshot(
            ip=ip, group_id=group_id, snapshot=snapshot, actor_user_id=actor_user_id,
            root_minutes_id=root_minutes_id, version=new_version,
        )

        with SessionLocal() as Session:
            with Session.begin():
                for approved_version_id in approved_version_ids:
                    cls.__archive_for_revision(
                        Session, minutes_id=approved_version_id, group_id=group_id,
                        actor_user_id=actor_user_id, new_minutes_id=new_minutes_id)
                Session.add(meeting_minutes_history_model.MeetingMinutesHistory(
                    minutes_id=new_minutes_id, group_id=group_id, user_id=actor_user_id,
                    action_type=meeting_minutes_history_model.MeetingMinutesHistoryActionType.RESTORED,
                    old_value=str(minutes_id), new_value=None,
                ))
        return new_minutes_id

    @staticmethod
    def __load_snapshot(
        Session: OrmSession, minutes: meeting_minutes_model.MeetingMinutes,
    ) -> _MinutesSnapshot:
        agenda_rows = Session.query(meeting_agenda_item_model.MeetingAgendaItem).filter(
            meeting_agenda_item_model.MeetingAgendaItem.minutes_id == minutes.id,
        ).order_by(meeting_agenda_item_model.MeetingAgendaItem.sort_order).all()
        participant_rows = Session.query(meeting_participant_model.MeetingParticipant).filter(
            meeting_participant_model.MeetingParticipant.minutes_id == minutes.id,
        ).all()
        attachment_rows = Session.query(meeting_attachment_model.MeetingAttachment).filter(
            meeting_attachment_model.MeetingAttachment.minutes_id == minutes.id,
        ).all()
        return _MinutesSnapshot(
            subject=minutes.subject,
            meeting_date=minutes.meeting_date,
            location=minutes.location,
            calendar_event_id=minutes.calendar_event_id,
            minute_taker_id=minutes.minute_taker_id,
            agenda=[
                _AgendaSnapshot(
                    id=agenda.id, sort_order=agenda.sort_order, title=agenda.title,
                    content_html=agenda.content_html, presenter_id=agenda.presenter_id,
                )
                for agenda in agenda_rows
            ],
            participants=[
                _ParticipantSnapshot(
                    user_id=p.user_id, display_name=p.display_name, role=p.role,
                    presence=p.presence, attendance_mode=p.attendance_mode,
                    presence_note=p.presence_note, group_role_name=p.group_role_name,
                )
                for p in participant_rows
            ],
            attachments=[_AttachmentSnapshot(file_id=a.file_id, label=a.label) for a in attachment_rows],
            tags=LoadTagsByMinutesIds(Session, [minutes.id]).get(minutes.id, []),
        )

    @staticmethod
    def __create_version_from_snapshot(
        ip: str, group_id: UUID, snapshot: _MinutesSnapshot, actor_user_id: UUID | None,
        root_minutes_id: UUID, version: int,
    ) -> UUID:
        new_minutes_id = CreateMeetingMinutes(
            ip=ip, group_id=group_id, subject=snapshot.subject, meeting_date=snapshot.meeting_date,
            location=snapshot.location, calendar_event_id=snapshot.calendar_event_id,
            minute_taker_id=snapshot.minute_taker_id, actor_user_id=actor_user_id,
            root_minutes_id=root_minutes_id, version=version,
        )
        for agenda in snapshot.agenda:
            CreateAgendaItem(
                ip=ip, minutes_id=new_minutes_id, sort_order=agenda.sort_order, title=agenda.title,
                content_html=agenda.content_html,
                presenter_id=agenda.presenter_id, actor_user_id=actor_user_id,
            )
        for participant in snapshot.participants:
            CreateParticipant(
                ip=ip, minutes_id=new_minutes_id, role=participant.role, actor_user_id=actor_user_id,
                user_id=participant.user_id, display_name=participant.display_name,
                presence=participant.presence, attendance_mode=participant.attendance_mode,
                presence_note=participant.presence_note, group_role_name=participant.group_role_name,
            )
        for attachment in snapshot.attachments:
            LinkAttachment(
                ip=ip, minutes_id=new_minutes_id, file_id=attachment.file_id,
                actor_user_id=actor_user_id, label=attachment.label,
            )
        if snapshot.tags:
            AddMeetingMinutesTags(
                ip=ip, minutes_id=new_minutes_id, group_id=group_id, tags=snapshot.tags,
                actor_user_id=actor_user_id, record_history=False)
        return new_minutes_id

    @staticmethod
    def __archive_for_revision(
        Session: OrmSession, minutes_id: UUID, group_id: UUID, actor_user_id: UUID | None, new_minutes_id: UUID,
    ) -> None:
        old_minutes = Session.query(meeting_minutes_model.MeetingMinutes).filter(
            meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
        if old_minutes is not None:
            old_minutes.status = MeetingMinutesStatus.ARCHIVED
            old_minutes.updated_at = datetime.datetime.now(config.Timezone_OBJ)
        Session.add(meeting_minutes_history_model.MeetingMinutesHistory(
            minutes_id=minutes_id, group_id=group_id, user_id=actor_user_id,
            action_type=meeting_minutes_history_model.MeetingMinutesHistoryActionType.ARCHIVED_FOR_REVISION,
            old_value=None, new_value=str(new_minutes_id),
        ))

    @staticmethod
    def __send_finalized_notification(
        ip: str, group_id: UUID, witness_user_ids: list[UUID], subject: str, meeting_date_str: str,
        minutes_id: UUID | None = None, actor_user_id: UUID | None = None,
    ) -> None:
        if not witness_user_ids:
            return
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        try:
            notifier = MinutesFinalized(
                receiver_user_id=witness_user_ids, minutes_subject=subject,
                group_name=group_name, meeting_date=meeting_date_str,
            ).with_context(group_id=group_id, entity_type="minutes", entity_id=minutes_id, actor_user_id=actor_user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(ip, {"error_type": type(e).__name__, "error_message": str(e)}, "Finalize notification send failed.")

    @staticmethod
    def __send_recalled_notification(
        ip: str, group_id: UUID, witness_user_ids: list[UUID], subject: str,
        minutes_id: UUID | None = None, actor_user_id: UUID | None = None,
    ) -> None:
        if not witness_user_ids:
            return
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        try:
            notifier = MinutesRecalled(
                receiver_user_id=witness_user_ids, minutes_subject=subject, group_name=group_name,
            ).with_context(group_id=group_id, entity_type="minutes", entity_id=minutes_id, actor_user_id=actor_user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(ip, {"error_type": type(e).__name__, "error_message": str(e)}, "Recall notification send failed.")

    @staticmethod
    def __send_approved_notification(
        ip: str, group_id: UUID, minute_taker_id: UUID | None, subject: str,
        minutes_id: UUID | None = None, actor_user_id: UUID | None = None,
    ) -> None:
        if minute_taker_id is None:
            return
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        try:
            notifier = MinutesApproved(
                receiver_user_id=minute_taker_id, minutes_subject=subject, group_name=group_name,
            ).with_context(group_id=group_id, entity_type="minutes", entity_id=minutes_id, actor_user_id=actor_user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(ip, {"error_type": type(e).__name__, "error_message": str(e)}, "Approved notification send failed.")

    @staticmethod
    def __send_rejected_notification(
        ip: str, group_id: UUID, minute_taker_id: UUID | None, subject: str, reason: str,
        minutes_id: UUID | None = None, actor_user_id: UUID | None = None,
    ) -> None:
        if minute_taker_id is None:
            return
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        try:
            notifier = MinutesRejected(
                receiver_user_id=minute_taker_id, minutes_subject=subject,
                group_name=group_name, rejection_reason=reason,
            ).with_context(group_id=group_id, entity_type="minutes", entity_id=minutes_id, actor_user_id=actor_user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(ip, {"error_type": type(e).__name__, "error_message": str(e)}, "Rejected notification send failed.")

    @staticmethod
    def __load_agenda_item_snapshot(ip: str, agenda_item_id: UUID) -> tuple[str | None, UUID, str]:
        with SessionLocal() as Session:
            row = Session.query(meeting_agenda_item_model.MeetingAgendaItem).filter(
                meeting_agenda_item_model.MeetingAgendaItem.id == agenda_item_id).first()
            if row is None:
                raise RecordNotFoundError(
                    ip=ip, extra={"agenda_item_id": str(agenda_item_id)}, message="A napirendi pont nem található.")
            return row.content_html, row.minutes_id, row.title

    @staticmethod
    def __get_minutes_subject(minutes_id: UUID) -> str | None:
        with SessionLocal() as Session:
            row = Session.query(meeting_minutes_model.MeetingMinutes.subject).filter(
                meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
            return row.subject if row is not None else None

    @classmethod
    def __send_mention_notification(
        cls, ip: str, group_id: UUID, mentioned_user_ids: list[UUID], minutes_id: UUID,
        agenda_item_title: str,
    ) -> None:
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        subject = cls.__get_minutes_subject(minutes_id) or agenda_item_title
        try:
            notifier = UserMentionedInMinutes(
                receiver_user_id=mentioned_user_ids, minutes_subject=subject,
                group_name=group_name, agenda_item_title=agenda_item_title,
            ).with_context(group_id=group_id, entity_type="minutes", entity_id=minutes_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(ip, {"error_type": type(e).__name__, "minutes_id": str(minutes_id), "error_message": str(e)}, "Mention notification send failed.")

    @classmethod
    def search_mention_users(
        cls, ip: str, group_id: UUID, query: str, limit: int = 10,
    ) -> list[tuple[UUID, str, str | None]]:
        """Csoporttagok részleges név/felhasználónév keresése a napirendi pont
        rich text szerkesztőjének `@mention` autocomplete-jéhez."""
        return SearchGroupUsers(ip=ip, group_id=group_id, query=query, limit=limit)

    @staticmethod
    def __create_approved_post(ip: str, group_id: UUID, actor_user_id: UUID, subject: str) -> None:
        if config.MEETING_MINUTES_POST_CATEGORY_ID is None:
            return
        try:
            PostServices.create_post(
                ip=ip,
                user_id=actor_user_id,
                title=f"Új jegyzőkönyv elérhető: {subject}",
                content=f"A(z) „{subject}” jegyzőkönyvet minden hitelesítő jóváhagyta.",
                is_global=False,
                group_id=GroupID().encode(group_id),
                category_id=config.MEETING_MINUTES_POST_CATEGORY_ID,
            )
        except Exception as e:
            logger.error(ip, {"error_type": type(e).__name__, "group_id": str(group_id), "error_message": str(e)}, "Jegyzőkönyv jóváhagyási Post létrehozása sikertelen.")

    # ------------------------------------------------------------------
    # 4. fázis: Calendar résztvevő-import (kétlépéses jóváhagyással)
    # ------------------------------------------------------------------

    @classmethod
    def get_calendar_attendance_candidates(
        cls, ip: str, minutes_id: UUID, group_id: UUID, event_id: UUID | None = None,
    ) -> list[AttendanceCandidate]:
        """A naptáresemény meghívottjainak / RSVP-zőinek / jelenlévőinek jelölt-listája -
        csak olvas, semmit nem ír adatbázisba. `event_id` hiányában a jegyzőkönyvhöz kötött
        eseményt használja. A frontend ebből épít kipipálható listát (szerep, jelenlét
        választóval); a tényleges felvétel a `confirm_participants_from_event` hívással
        történik, csak a kézzel kiválasztott felhasználókra."""
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        resolved_event_id = event_id or cls.__get_linked_calendar_event_id(minutes_id)
        if resolved_event_id is None:
            raise ValidationError(
                ip=ip, extra={"minutes_id": str(minutes_id)},
                message=(
                    "A jegyzőkönyvhöz nincs naptáresemény kötve, "
                    "és a calendar_event_id sincs megadva."
                ),
            )
        EnsureCalendarEventInGroup(ip=ip, event_id=resolved_event_id, group_id=group_id)
        return GetCalendarAttendanceCandidates(
            ip=ip, minutes_id=minutes_id, event_id=resolved_event_id, group_id=group_id)

    @staticmethod
    def __get_linked_calendar_event_id(minutes_id: UUID) -> UUID | None:
        with SessionLocal() as Session:
            row = Session.query(meeting_minutes_model.MeetingMinutes.calendar_event_id).filter(
                meeting_minutes_model.MeetingMinutes.id == minutes_id).first()
            return row[0] if row is not None else None

    @classmethod
    def confirm_participants_from_event(
        cls,
        ip: str,
        minutes_id: UUID,
        group_id: UUID,
        actor_user_id: UUID | None,
        selected_user_ids: list[UUID] | None = None,
        selections: list[EventParticipantSelection] | None = None,
    ) -> list[UUID]:
        """Csak a kézzel kiválasztott felhasználókat veszi fel résztvevőnek - a már
        felvetteket kihagyja, nincs duplikáció.

        `selections`: személyenként szerep és jelenlét (mérték, mód, megjegyzés).
        `selected_user_ids`: régi forma, ATTENDEE szerepkörrel. Ha valaki mindkettőben
        szerepel, a `selections` az irányadó. Megadott jelenlét hiányában a kötött esemény
        jelenléti jelöléséből (ott volt / nem volt) töltődik elő. A csoportbeli szerepkör a
        felvétel pillanatában rögzül (snapshot).
        """
        cls._ensure_minutes_belongs_to_group(ip=ip, minutes_id=minutes_id, group_id=group_id)
        merged = cls.__merge_event_selections(selections or [], selected_user_ids or [])

        with SessionLocal() as Session:
            existing_user_ids = {
                p.user_id
                for p in Session.query(meeting_participant_model.MeetingParticipant).filter(
                    meeting_participant_model.MeetingParticipant.minutes_id == minutes_id).all()
                if p.user_id is not None
            }
        new_selections = [selection for selection in merged if selection.user_id not in existing_user_ids]
        if not new_selections:
            return []

        new_user_ids = [selection.user_id for selection in new_selections]
        attended_by_user = cls.__get_linked_event_attendance(minutes_id, new_user_ids)
        group_role_names = cls.__get_group_role_names(ip, group_id, new_user_ids)
        minute_taker_id = cls.__get_minute_taker_id(minutes_id)

        # Előbb mindenkit ellenőrzünk, hogy egy hibás sor miatt ne maradjon félkész felvétel.
        prepared: list[tuple[UUID, MeetingParticipantRole, MeetingParticipantPresence | None,
                             MeetingParticipantAttendanceMode | None, str | None]] = []
        for selection in new_selections:
            role = cls._to_participant_role(ip=ip, role=selection.role)
            cls.ensure_participant_allowed(
                ip=ip, group_id=group_id, role=role, user_id=selection.user_id,
                minute_taker_id=minute_taker_id)
            presence = cls._to_presence(ip=ip, presence=selection.presence)
            if presence is None:
                presence = PresenceFromAttended(attended_by_user.get(selection.user_id))
            attendance_mode = cls._to_attendance_mode(ip=ip, attendance_mode=selection.attendance_mode)
            prepared.append((selection.user_id, role, presence, attendance_mode, selection.presence_note))

        return [
            CreateParticipant(
                ip=ip, minutes_id=minutes_id, role=role, actor_user_id=actor_user_id, user_id=user_id,
                presence=presence, attendance_mode=attendance_mode, presence_note=presence_note,
                group_role_name=group_role_names.get(user_id),
            )
            for user_id, role, presence, attendance_mode, presence_note in prepared
        ]

    @staticmethod
    def __merge_event_selections(
        selections: list[EventParticipantSelection], selected_user_ids: list[UUID],
    ) -> list[EventParticipantSelection]:
        merged: dict[UUID, EventParticipantSelection] = {}
        for selection in selections:
            merged.setdefault(selection.user_id, selection)
        for user_id in selected_user_ids:
            merged.setdefault(user_id, EventParticipantSelection(user_id=user_id))
        return list(merged.values())

    @classmethod
    def __get_linked_event_attendance(cls, minutes_id: UUID, user_ids: list[UUID]) -> dict[UUID, bool]:
        """A jegyzőkönyvhöz kötött esemény jelenléti jelölései a megadott felhasználókra."""
        event_id = cls.__get_linked_calendar_event_id(minutes_id)
        if event_id is None:
            return {}
        with SessionLocal() as Session:
            attendances = Session.query(event_attendance_model.EventAttendance).filter(
                event_attendance_model.EventAttendance.event_id == event_id,
                event_attendance_model.EventAttendance.user_id.in_(user_ids),
            ).all()
            return {attendance.user_id: attendance.attended for attendance in attendances}
