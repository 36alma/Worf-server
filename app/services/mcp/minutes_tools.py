import datetime
from typing import Any, Literal
from uuid import UUID

from core import ValidationError
from services.files.utils.get.files_id import FileID
from services.group.utils.get.group_id import GroupID
from services.mcp.access_control import ensure_group_read_access, ensure_scope
from services.mcp.auth import require_mcp_identity
from services.minutes import MeetingMinutesServices
from schemas.IN.minutes import EventParticipantSelection as EventParticipantSelectionIn
from services.minutes.minutes import EventParticipantSelection, WitnessIssue
from services.minutes.export.service import MinutesPdfExportService
from services.minutes.importer.service import MinutesImportService
from services.minutes.utils.get.calendar_candidates import serialize_attendance_candidate
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.minutes.utils.get.encode import encode_minutes_payload
from services.user.utils.get.user_id_corver import UserID

_group_id_codec = GroupID()
_minutes_id_codec = MeetingMinutesIDCorver()
_user_id_codec = UserID()
_file_id_codec = FileID()
_minutes_service = MeetingMinutesServices()


def _decode_group_id(group_id: str) -> UUID:
    try:
        return _group_id_codec.decode(group_id)
    except Exception:
        raise ValidationError(ip="Unknown", message="A group_id mező nem érvényes csoport azonosító.", extra={})


def _decode_minutes_id(value: str, field_name: str) -> UUID:
    try:
        return _minutes_id_codec.decode(value)
    except Exception:
        raise ValidationError(
            ip="Unknown", message="Érvénytelen titkosított jegyzőkönyv azonosító.", extra={"field": field_name})


def _encode_witness_issues(issues: list[WitnessIssue]) -> list[dict[str, str]]:
    return [
        {"participant_id": _minutes_id_codec.encode(issue.participant_id), "code": issue.code.value}
        for issue in issues
    ]


def _decode_user_id(value: str, field_name: str) -> UUID:
    try:
        return _user_id_codec.decode(value)
    except Exception:
        raise ValidationError(
            ip="Unknown", message="Érvénytelen titkosított felhasználó azonosító.", extra={"field": field_name})


def _decode_optional_user_id(value: str | None, field_name: str) -> UUID | None:
    if value is None:
        return None
    try:
        return _user_id_codec.decode(value)
    except Exception:
        raise ValidationError(
            ip="Unknown", message="Érvénytelen titkosított felhasználó azonosító.", extra={"field": field_name})


def _decode_optional_calendar_event_id(value: str | None) -> UUID | None:
    if value is None:
        return None
    try:
        return UUID(value)
    except (ValueError, TypeError):
        raise ValidationError(ip="Unknown", message="A calendar_event_id mező nem érvényes UUID.", extra={})


def _decode_file_id(value: str) -> UUID:
    try:
        return _file_id_codec.decode(value)
    except Exception:
        raise ValidationError(ip="Unknown", message="A file_id mező nem érvényes titkosított fájl azonosító.", extra={})


# ----------------------------------------------------------------------
# Jegyzőkönyv fejléc
# ----------------------------------------------------------------------

def create_minutes_impl(
    group_id: str, subject: str, meeting_date: datetime.datetime, minute_taker_id: str,
    location: str | None = None, calendar_event_id: str | None = None,
) -> dict[str, str]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.create') on
    # api/v1/minutes_route.py::createminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.create")
    ensure_scope(identity, "group.minutes.create")
    minutes_id = _minutes_service.create(
        ip=identity.ip, group_id=gid, subject=subject, meeting_date=meeting_date,
        actor_user_id=identity.user_id, location=location,
        calendar_event_id=_decode_optional_calendar_event_id(calendar_event_id),
        minute_taker_id=_decode_user_id(minute_taker_id, "minute_taker_id"),
    )
    return {"minutes_id": _minutes_id_codec.encode(minutes_id)}


def modify_minutes_impl(
    group_id: str, minutes_id: str, subject: str | None = None, location: str | None = None,
    meeting_date: datetime.datetime | None = None, calendar_event_id: str | None = None,
    minute_taker_id: str | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::modifyminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    changes = _minutes_service.modify(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id, subject=subject, location=location, meeting_date=meeting_date,
        calendar_event_id=_decode_optional_calendar_event_id(calendar_event_id),
        minute_taker_id=_decode_optional_user_id(minute_taker_id, "minute_taker_id"),
    )
    return {"minutes_id": minutes_id, "changes": changes}


def delete_minutes_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.delete') on
    # api/v1/minutes_route.py::deleteminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.delete")
    ensure_scope(identity, "group.minutes.delete")
    deleted = _minutes_service.delete(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id,
    )
    return {"minutes_id": minutes_id, "deleted": deleted}


def get_minutes_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.read') on
    # api/v1/minutes_route.py::getminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.read")
    ensure_scope(identity, "group.minutes.read")
    detail = _minutes_service.get(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        viewer_user_id=identity.user_id)
    return encode_minutes_payload(detail.model_dump())


def list_minutes_impl(
    group_id: str, page_number: int = 1, load_number: int = 20, status: str | None = None,
    date_from: datetime.datetime | None = None, date_to: datetime.datetime | None = None,
    tag: str | None = None, archived: bool | None = False, calendar_event_id: str | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.read') on
    # api/v1/minutes_route.py::listminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.read")
    ensure_scope(identity, "group.minutes.read")
    result = _minutes_service.list_minutes(
        ip=identity.ip, group_id=gid, page_number=page_number, load_number=load_number,
        status=status, date_from=date_from, date_to=date_to, tag=tag, archived=archived,
        calendar_event_id=_decode_optional_calendar_event_id(calendar_event_id),
    )
    return {
        "minutes": [encode_minutes_payload(item.model_dump()) for item in result["minutes"]],
        "total_minutes": result["total_minutes"],
        "total_pages": result["total_pages"],
        "current_page": result["current_page"],
    }


# ----------------------------------------------------------------------
# Archiválás, kuka (soft delete), címkék
# ----------------------------------------------------------------------

def archive_minutes_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.archive') on
    # api/v1/minutes_route.py::archiveminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.archive")
    ensure_scope(identity, "group.minutes.archive")
    archived = _minutes_service.archive(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id)
    return {"minutes_id": minutes_id, "archived": archived}


def unarchive_minutes_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.archive') on
    # api/v1/minutes_route.py::unarchiveminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.archive")
    ensure_scope(identity, "group.minutes.archive")
    unarchived = _minutes_service.unarchive(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id)
    return {"minutes_id": minutes_id, "unarchived": unarchived}


def list_minutes_trash_impl(group_id: str, page_number: int = 1, load_number: int = 20) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.delete') on
    # api/v1/minutes_route.py::listtrashedminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.delete")
    ensure_scope(identity, "group.minutes.delete")
    result = _minutes_service.list_trash(
        ip=identity.ip, group_id=gid, page_number=page_number, load_number=load_number)
    return {
        "minutes": [encode_minutes_payload(item) for item in result["minutes"]],
        "total_minutes": result["total_minutes"],
        "total_pages": result["total_pages"],
        "current_page": result["current_page"],
    }


def restore_deleted_minutes_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.delete') on
    # api/v1/minutes_route.py::restoredeletedminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.delete")
    ensure_scope(identity, "group.minutes.delete")
    restored = _minutes_service.restore_deleted(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id)
    return {"minutes_id": minutes_id, "restored": restored}


def add_minutes_tags_impl(group_id: str, minutes_id: str, tags: list[str]) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::addminutestags.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    current = _minutes_service.add_tags(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        tags=tags, actor_user_id=identity.user_id)
    return {"minutes_id": minutes_id, "tags": current}


def remove_minutes_tags_impl(group_id: str, minutes_id: str, tags: list[str]) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::removeminutestags.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    current = _minutes_service.remove_tags(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        tags=tags, actor_user_id=identity.user_id)
    return {"minutes_id": minutes_id, "tags": current}


def list_minutes_tags_impl(group_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.read') on
    # api/v1/minutes_route.py::listminutestags.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.read")
    ensure_scope(identity, "group.minutes.read")
    return {"tags": _minutes_service.list_tags(ip=identity.ip, group_id=gid)}


# ----------------------------------------------------------------------
# Napirendi pontok
# ----------------------------------------------------------------------

def create_agenda_item_impl(
    group_id: str, minutes_id: str, sort_order: int, title: str,
    content_html: str | None = None, presenter_id: str | None = None,
) -> dict[str, str]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::createagendaitem.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    agenda_item_id = _minutes_service.add_agenda_item(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        sort_order=sort_order, title=title, actor_user_id=identity.user_id,
        content_html=content_html,
        presenter_id=_decode_optional_user_id(presenter_id, "presenter_id"),
    )
    return {"agenda_item_id": _minutes_id_codec.encode(agenda_item_id)}


def modify_agenda_item_impl(
    group_id: str, agenda_item_id: str, sort_order: int | None = None, title: str | None = None,
    content_html: str | None = None, presenter_id: str | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::modifyagendaitem.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    changes = _minutes_service.modify_agenda_item(
        ip=identity.ip, agenda_item_id=_decode_minutes_id(agenda_item_id, "agenda_item_id"), group_id=gid,
        actor_user_id=identity.user_id, sort_order=sort_order, title=title,
        content_html=content_html,
        presenter_id=_decode_optional_user_id(presenter_id, "presenter_id"),
    )
    return {"agenda_item_id": agenda_item_id, "changes": changes}


def delete_agenda_item_impl(group_id: str, agenda_item_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::deleteagendaitem.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    deleted = _minutes_service.delete_agenda_item(
        ip=identity.ip, agenda_item_id=_decode_minutes_id(agenda_item_id, "agenda_item_id"), group_id=gid,
        actor_user_id=identity.user_id,
    )
    return {"agenda_item_id": agenda_item_id, "deleted": deleted}


# ----------------------------------------------------------------------
# Résztvevők
# ----------------------------------------------------------------------

def add_participant_impl(
    group_id: str, minutes_id: str, role: str, user_id: str | None = None,
    display_name: str | None = None, presence: str | None = None, attendance_mode: str | None = None,
    presence_note: str | None = None,
) -> dict[str, str]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::addparticipant.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    participant_id = _minutes_service.add_participant(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid, role=role,
        actor_user_id=identity.user_id, user_id=_decode_optional_user_id(user_id, "user_id"),
        display_name=display_name, presence=presence, attendance_mode=attendance_mode,
        presence_note=presence_note,
    )
    return {"participant_id": _minutes_id_codec.encode(participant_id)}


def modify_participant_impl(
    group_id: str, participant_id: str, role: str | None = None, display_name: str | None = None,
    presence: str | None = None, attendance_mode: str | None = None, presence_note: str | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::modifyparticipant.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    changes = _minutes_service.modify_participant(
        ip=identity.ip, participant_id=_decode_minutes_id(participant_id, "participant_id"), group_id=gid,
        actor_user_id=identity.user_id, role=role, display_name=display_name,
        presence=presence, attendance_mode=attendance_mode, presence_note=presence_note,
    )
    return {"participant_id": participant_id, "changes": changes}


def remove_participant_impl(group_id: str, participant_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::removeparticipant.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    removed = _minutes_service.remove_participant(
        ip=identity.ip, participant_id=_decode_minutes_id(participant_id, "participant_id"), group_id=gid,
        actor_user_id=identity.user_id,
    )
    return {"participant_id": participant_id, "removed": removed}


# ----------------------------------------------------------------------
# Mellékletek
# ----------------------------------------------------------------------

def link_attachment_impl(group_id: str, minutes_id: str, file_id: str, label: str | None = None) -> dict[str, str]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.attachment.manage') on
    # api/v1/minutes_route.py::linkattachment.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.attachment.manage")
    ensure_scope(identity, "group.minutes.attachment.manage")
    attachment_id = _minutes_service.link_attachment(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        file_id=_decode_file_id(file_id), actor_user_id=identity.user_id, label=label,
    )
    return {"attachment_id": _minutes_id_codec.encode(attachment_id)}


def unlink_attachment_impl(group_id: str, attachment_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.attachment.manage') on
    # api/v1/minutes_route.py::unlinkattachment.
    ensure_group_read_access(
        ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.attachment.manage")
    ensure_scope(identity, "group.minutes.attachment.manage")
    unlinked = _minutes_service.unlink_attachment(
        ip=identity.ip, attachment_id=_decode_minutes_id(attachment_id, "attachment_id"), group_id=gid,
        actor_user_id=identity.user_id,
    )
    return {"attachment_id": attachment_id, "unlinked": unlinked}


# ----------------------------------------------------------------------
# Export
# ----------------------------------------------------------------------

def export_minutes_pdf_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    mid = _decode_minutes_id(minutes_id, "minutes_id")
    # Mirrors @RequiredGroupPermissions('group.minutes.read') on
    # api/v1/minutes_route.py::exportpdf.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.read")
    ensure_scope(identity, "group.minutes.read")
    file_id, cached = MinutesPdfExportService.export(
        ip=identity.ip, minutes_id=mid, group_id=gid, actor_user_id=identity.user_id)
    return {"minutes_id": minutes_id, "file_id": _file_id_codec.encode(file_id), "cached": cached}


# ----------------------------------------------------------------------
# Állapotgép
# ----------------------------------------------------------------------

def finalize_minutes_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.finalize') on
    # api/v1/minutes_route.py::finalizeminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.finalize")
    ensure_scope(identity, "group.minutes.finalize")
    schema = _minutes_service.finalize(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id,
    )
    return {"minutes_id": minutes_id, "status": schema.status}


def cast_witness_vote_impl(
    group_id: str, minutes_id: str, decision: Literal["APPROVE", "REJECT"], reason: str | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.approve') on
    # api/v1/minutes_route.py::castwitnessvote. The service layer additionally
    # enforces that the caller is listed as a WITNESS on this specific record.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.approve")
    ensure_scope(identity, "group.minutes.approve")
    schema = _minutes_service.cast_witness_vote(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id, decision=decision, reason=reason,
    )
    return {"minutes_id": minutes_id, "status": schema.status}


def revise_minutes_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::reviseminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    new_minutes_id = _minutes_service.revise(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id,
    )
    return {
        "minutes_id": minutes_id,
        "new_minutes_id": _minutes_id_codec.encode(new_minutes_id),
        "warnings": _encode_witness_issues(
            _minutes_service.list_witness_issues(ip=identity.ip, minutes_id=new_minutes_id, group_id=gid)),
    }


def recall_minutes_impl(group_id: str, minutes_id: str, notify: bool = True) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.finalize') on
    # api/v1/minutes_route.py::recallminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.finalize")
    ensure_scope(identity, "group.minutes.finalize")
    schema = _minutes_service.recall(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id, notify=notify)
    return {"minutes_id": minutes_id, "status": schema.status}


def list_witness_candidates_impl(
    group_id: str, minutes_id: str | None = None, query: str = "", limit: int = 20,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::listwitnesscandidates.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    candidates = _minutes_service.list_witness_candidates(
        ip=identity.ip, group_id=gid,
        minutes_id=_decode_minutes_id(minutes_id, "minutes_id") if minutes_id is not None else None,
        query=query, limit=max(1, min(limit, 50)))
    return {
        "minutes_id": minutes_id,
        "candidates": [
            {
                "user_id": _user_id_codec.encode(candidate.user_id),
                "username": candidate.username,
                "full_name": candidate.full_name,
                "participant_id": (
                    _minutes_id_codec.encode(candidate.participant_id)
                    if candidate.participant_id is not None else None
                ),
                "participant_role": candidate.participant_role,
            }
            for candidate in candidates
        ],
    }


def list_minute_taker_candidates_impl(
    group_id: str, minutes_id: str | None = None, query: str = "", limit: int = 20,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.read') on
    # api/v1/minutes_route.py::listminutetakercandidates.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.read")
    ensure_scope(identity, "group.minutes.read")
    candidates = _minutes_service.list_minute_taker_candidates(
        ip=identity.ip, group_id=gid,
        minutes_id=_decode_minutes_id(minutes_id, "minutes_id") if minutes_id is not None else None,
        query=query, limit=max(1, min(limit, 50)))
    return {
        "candidates": [
            {"user_id": _user_id_codec.encode(user_id), "username": username, "full_name": full_name}
            for user_id, username, full_name in candidates
        ],
    }


def list_all_pending_witness_minutes_impl(page_number: int = 1, load_number: int = 20) -> dict[str, Any]:
    identity = require_mcp_identity()
    # Nincs group_id: a jogosultságot (aktív tag + `read` és `approve` a szerepkörön) maga a lekérdezés
    # érvényesíti csoportonként. A scope a szokásos `group.minutes.approve`.
    ensure_scope(identity, "group.minutes.approve")
    result = _minutes_service.list_pending_witness_minutes_all_groups(
        ip=identity.ip, user_id=identity.user_id, page_number=page_number, load_number=load_number)
    return {
        "minutes": [encode_minutes_payload(item.model_dump()) for item in result["minutes"]],
        "total_minutes": result["total_minutes"],
        "total_pages": result["total_pages"],
        "current_page": result["current_page"],
    }


def list_pending_witness_minutes_impl(
    group_id: str, page_number: int = 1, load_number: int = 20,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.approve') on
    # api/v1/minutes_route.py::listpendingwitnessminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.approve")
    ensure_scope(identity, "group.minutes.approve")
    result = _minutes_service.list_pending_witness_minutes(
        ip=identity.ip, group_id=gid, user_id=identity.user_id, page_number=page_number, load_number=load_number)
    return {
        "minutes": [encode_minutes_payload(item.model_dump()) for item in result["minutes"]],
        "total_minutes": result["total_minutes"],
        "total_pages": result["total_pages"],
        "current_page": result["current_page"],
    }


def list_minutes_versions_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.read') on
    # api/v1/minutes_route.py::listminutesversions.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.read")
    ensure_scope(identity, "group.minutes.read")
    versions = _minutes_service.list_versions(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid)
    return {"versions": [encode_minutes_payload(item.model_dump()) for item in versions]}


def restore_minutes_version_impl(group_id: str, minutes_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::restoreminutes.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    new_minutes_id = _minutes_service.restore(
        ip=identity.ip, minutes_id=_decode_minutes_id(minutes_id, "minutes_id"), group_id=gid,
        actor_user_id=identity.user_id,
    )
    return {
        "minutes_id": minutes_id,
        "new_minutes_id": _minutes_id_codec.encode(new_minutes_id),
        "warnings": _encode_witness_issues(
            _minutes_service.list_witness_issues(ip=identity.ip, minutes_id=new_minutes_id, group_id=gid)),
    }


# ----------------------------------------------------------------------
# Import (3. fázis) és Task/Calendar integráció (4. fázis)
# ----------------------------------------------------------------------

def analyze_minutes_import_impl(group_id: str, file_id: str) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.create') on
    # api/v1/minutes_route.py::analyzeimport.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.create")
    ensure_scope(identity, "group.minutes.create")
    proposal = MinutesImportService.analyze(ip=identity.ip, group_id=gid, file_id=_decode_file_id(file_id))
    return proposal.model_dump(mode="json")


def list_calendar_attendance_candidates_impl(
    group_id: str, minutes_id: str, calendar_event_id: str | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::getcalendarattendancecandidates.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    event_id = _decode_optional_calendar_event_id(calendar_event_id)
    mid = _decode_minutes_id(minutes_id, "minutes_id")
    candidates = _minutes_service.get_calendar_attendance_candidates(
        ip=identity.ip, minutes_id=mid, group_id=gid, event_id=event_id)
    return {
        "minutes_id": minutes_id,
        "candidates": [
            serialize_attendance_candidate(candidate, _user_id_codec.encode(candidate.user_id))
            for candidate in candidates
        ],
    }


def confirm_participants_from_event_impl(
    group_id: str, minutes_id: str, selected_user_ids: list[str] | None = None,
    participants: list[EventParticipantSelectionIn] | None = None,
) -> dict[str, Any]:
    identity = require_mcp_identity()
    gid = _decode_group_id(group_id)
    # Mirrors @RequiredGroupPermissions('group.minutes.modify') on
    # api/v1/minutes_route.py::confirmparticipantsfromevent.
    ensure_group_read_access(ip=identity.ip, group_id=gid, user_id=identity.user_id, permission="group.minutes.modify")
    ensure_scope(identity, "group.minutes.modify")
    mid = _decode_minutes_id(minutes_id, "minutes_id")
    resolved_user_ids = [
        decoded for raw_id in selected_user_ids or []
        if (decoded := _decode_optional_user_id(raw_id, "selected_user_ids")) is not None
    ]
    selections = [
        EventParticipantSelection(
            user_id=_decode_user_id(item.user_id, "participants.user_id"), role=item.role,
            presence=item.presence, attendance_mode=item.attendance_mode, presence_note=item.presence_note,
        )
        for item in participants or []
    ]
    new_participant_ids = _minutes_service.confirm_participants_from_event(
        ip=identity.ip, minutes_id=mid, group_id=gid,
        actor_user_id=identity.user_id, selected_user_ids=resolved_user_ids, selections=selections,
    )
    return {
        "minutes_id": minutes_id,
        "participant_ids": [_minutes_id_codec.encode(pid) for pid in new_participant_ids],
    }
