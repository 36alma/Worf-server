from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from core import AuthenticationError, ValidationError
from schemas.IN import (
    AgendaItemCreate,
    AgendaItemDelete,
    AgendaItemModify,
    AttachmentLink,
    AttachmentUnlink,
    MeetingMinutesArchive,
    MeetingMinutesCreate,
    MeetingMinutesDelete,
    MeetingMinutesExportPdf,
    MeetingMinutesFinalize,
    MeetingMinutesGet,
    MeetingMinutesImportAnalyze,
    MeetingMinutesImportConfirm,
    MeetingMinutesList,
    MeetingMinutesModify,
    MeetingMinutesRecall,
    MeetingMinutesRestore,
    MeetingMinutesRevise,
    MeetingMinutesTagList,
    MeetingMinutesTagsChange,
    MeetingMinutesTrashList,
    MeetingMinutesTrashRestore,
    MeetingMinutesUnarchive,
    MeetingMinutesVersions,
    MinuteTakerCandidates,
    MentionSearchUsers,
    ParticipantAdd,
    ParticipantCalendarCandidates,
    ParticipantConfirmFromEvent,
    ParticipantModify,
    ParticipantRemove,
    WitnessCandidates,
    WitnessPending,
    WitnessPendingAll,
    WitnessVote,
)
from services.auth.token.access import AccessTokenUserID
from services.files.utils.get.files_id import FileID
from services.group.utils.get.group_id import GroupID
from services.minutes import MeetingMinutesServices
from services.minutes.minutes import EventParticipantSelection, WitnessIssue
from services.minutes.export.service import MinutesPdfExportService
from services.minutes.importer.service import MinutesImportService
from services.minutes.utils.get.calendar_candidates import serialize_attendance_candidate
from services.minutes.utils.get.cover import MeetingMinutesIDCorver
from services.minutes.utils.get.encode import encode_minutes_payload
from services.minutes.utils.richtext.sanitize import PlainTextToRichTextHtml
from services.permissions import RequiredGroupPermissions
from services.permissions.group_scope import GroupNamesByID
from services.user.utils.get.user_id_corver import UserID
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(
    prefix="/v1/minutes",
    tags=["Minutes"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Minutes_API:
    def __init__(self) -> None:
        self.MINUTES = MeetingMinutesServices()
        self.minutes_id_cover = MeetingMinutesIDCorver()
        self.user_id_cover = UserID()
        self.group_id_cover = GroupID()
        self.file_id_cover = FileID()
        self._register_minutes_routes()
        self._register_archive_trash_routes()
        self._register_tag_routes()
        self._register_agenda_item_routes()
        self._register_participant_routes()
        self._register_attachment_routes()
        self._register_export_routes()
        self._register_state_machine_routes()
        self._register_witness_routes()
        self._register_import_routes()
        self._register_task_calendar_routes()
        self._register_mention_routes()

    @staticmethod
    def _get_ip(request: Request) -> str:
        ip = GetIP(request)
        if ip.strip():
            return ip
        raise AuthenticationError(ip=False, message="IP not found")

    def _to_group_uuid(self, ip: str, raw_value: str | None, field_name: str = "group_id") -> UUID | None:
        if raw_value is None:
            return None
        try:
            return self.group_id_cover.decode(raw_value)
        except Exception:
            try:
                return UUID(raw_value)
            except (ValueError, TypeError):
                raise ValidationError(ip=ip, message=f"A(z) {field_name} mező nem érvényes csoport azonosító.")

    @staticmethod
    def _encode_pending_payloads(ip: str, minutes_payloads: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Kódolt payloadok + `group_name`, hogy a keresztcsoportos kártyának ne kelljen külön
        `getusergroups` hívás a csoportnév feloldásához."""
        names = GroupNamesByID(ip=ip, group_ids=[payload["group_id"] for payload in minutes_payloads])
        return [
            {**encode_minutes_payload(payload), "group_name": names.get(payload["group_id"])}
            for payload in minutes_payloads
        ]

    def _require_group_uuid(self, ip: str, raw_value: str, field_name: str = "group_id") -> UUID:
        group_id = self._to_group_uuid(ip=ip, raw_value=raw_value, field_name=field_name)
        if group_id is None:
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező kötelező.")
        return group_id

    def _to_minutes_uuid(self, ip: str, raw_value: str | None, field_name: str) -> UUID | None:
        if raw_value is None:
            return None
        try:
            return self.minutes_id_cover.decode(raw_value)
        except Exception:
            raise ValidationError(
                ip=ip, message=f"A(z) {field_name} mező nem érvényes titkosított jegyzőkönyv azonosító.")

    def _require_minutes_uuid(self, ip: str, raw_value: str, field_name: str) -> UUID:
        minutes_uuid = self._to_minutes_uuid(ip=ip, raw_value=raw_value, field_name=field_name)
        if minutes_uuid is None:
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező kötelező.")
        return minutes_uuid

    def _to_user_uuid(self, ip: str, raw_value: str | None, field_name: str) -> UUID | None:
        if raw_value is None:
            return None
        try:
            return self.user_id_cover.decode(raw_value)
        except Exception:
            raise ValidationError(
                ip=ip, message=f"A(z) {field_name} mező nem érvényes titkosított felhasználó azonosító.")

    def _require_user_uuid(self, ip: str, raw_value: str, field_name: str) -> UUID:
        user_uuid = self._to_user_uuid(ip=ip, raw_value=raw_value, field_name=field_name)
        if user_uuid is None:
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező kötelező.")
        return user_uuid

    def _encode_witness_issues(self, issues: list[WitnessIssue]) -> list[dict[str, str]]:
        return [
            {"participant_id": self.minutes_id_cover.encode(issue.participant_id), "code": issue.code.value}
            for issue in issues
        ]

    def _to_calendar_event_uuid(self, ip: str, raw_value: str | None) -> UUID | None:
        if raw_value is None:
            return None
        try:
            return UUID(raw_value)
        except (ValueError, TypeError):
            raise ValidationError(ip=ip, message="A calendar_event_id mező nem érvényes UUID.")

    def _to_file_uuid(self, ip: str, raw_value: str, field_name: str = "file_id") -> UUID:
        try:
            return self.file_id_cover.decode(raw_value)
        except Exception:
            raise ValidationError(ip=ip, message=f"A(z) {field_name} mező nem érvényes titkosított fájl azonosító.")

    def _register_minutes_routes(self) -> None:
        @app.post("/create", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.create")
        def createminutes(user: MeetingMinutesCreate, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            minutes_id = self.MINUTES.create(
                ip=ip,
                group_id=group_id,
                subject=user.subject,
                meeting_date=user.meeting_date,
                location=user.location,
                calendar_event_id=self._to_calendar_event_uuid(ip=ip, raw_value=user.calendar_event_id),
                minute_taker_id=self._require_user_uuid(
                    ip=ip, raw_value=user.minute_taker_id, field_name="minute_taker_id"),
                actor_user_id=actor_user_id,
            )
            return {"minutes_id": self.minutes_id_cover.encode(minutes_id)}

        @app.post("/modify", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def modifyminutes(user: MeetingMinutesModify, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            changes = self.MINUTES.modify(
                ip=ip,
                minutes_id=minutes_id,
                group_id=group_id,
                actor_user_id=actor_user_id,
                subject=user.subject,
                location=user.location,
                meeting_date=user.meeting_date,
                calendar_event_id=self._to_calendar_event_uuid(ip=ip, raw_value=user.calendar_event_id),
                minute_taker_id=self._to_user_uuid(ip=ip, raw_value=user.minute_taker_id, field_name="minute_taker_id"),
            )
            return {"minutes_id": user.minutes_id, "changes": changes}

        @app.post("/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.minutes.delete")
        def deleteminutes(user: MeetingMinutesDelete, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            deleted = self.MINUTES.delete(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
            return {"minutes_id": user.minutes_id, "deleted": bool(deleted)}

        @app.post("/get", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.minutes.read")
        def getminutes(user: MeetingMinutesGet, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            viewer_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            detail = self.MINUTES.get(
                ip=ip, minutes_id=minutes_id, group_id=group_id, viewer_user_id=viewer_user_id)
            detail_payload: dict[str, Any] = detail.model_dump()
            return {"minutes": encode_minutes_payload(detail_payload)}

        @app.post("/list", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.minutes.read")
        def listminutes(user: MeetingMinutesList, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            result = self.MINUTES.list_minutes(
                ip=ip,
                group_id=group_id,
                page_number=user.page_number,
                load_number=user.load_number,
                status=user.status,
                date_from=user.date_from,
                date_to=user.date_to,
                tag=user.tag,
                archived=user.archived,
                calendar_event_id=self._to_calendar_event_uuid(ip=ip, raw_value=user.calendar_event_id),
            )
            minutes_payloads: list[dict[str, Any]] = [item.model_dump() for item in result["minutes"]]
            return {
                "minutes": [
                    encode_minutes_payload(payload) for payload in minutes_payloads
                ],
                "total_minutes": result["total_minutes"],
                "total_pages": result["total_pages"],
                "current_page": result["current_page"],
            }

    def _register_archive_trash_routes(self) -> None:
        @app.post("/archive", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.minutes.archive")
        def archiveminutes(user: MeetingMinutesArchive, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            archived = self.MINUTES.archive(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
            return {"minutes_id": user.minutes_id, "archived": bool(archived)}

        @app.post("/unarchive", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.minutes.archive")
        def unarchiveminutes(user: MeetingMinutesUnarchive, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            unarchived = self.MINUTES.unarchive(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
            return {"minutes_id": user.minutes_id, "unarchived": bool(unarchived)}

        @app.post("/trash/list", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.minutes.delete")
        def listtrashedminutes(user: MeetingMinutesTrashList, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            result = self.MINUTES.list_trash(
                ip=ip, group_id=group_id, page_number=user.page_number, load_number=user.load_number)
            return {
                "minutes": [encode_minutes_payload(payload) for payload in result["minutes"]],
                "total_minutes": result["total_minutes"],
                "total_pages": result["total_pages"],
                "current_page": result["current_page"],
            }

        @app.post("/trash/restore", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.minutes.delete")
        def restoredeletedminutes(user: MeetingMinutesTrashRestore, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            restored = self.MINUTES.restore_deleted(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
            return {"minutes_id": user.minutes_id, "restored": bool(restored)}

    def _register_tag_routes(self) -> None:
        @app.post("/tag/add", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def addminutestags(user: MeetingMinutesTagsChange, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            tags = self.MINUTES.add_tags(
                ip=ip, minutes_id=minutes_id, group_id=group_id, tags=user.tags, actor_user_id=actor_user_id)
            return {"minutes_id": user.minutes_id, "tags": tags}

        @app.post("/tag/remove", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def removeminutestags(user: MeetingMinutesTagsChange, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            tags = self.MINUTES.remove_tags(
                ip=ip, minutes_id=minutes_id, group_id=group_id, tags=user.tags, actor_user_id=actor_user_id)
            return {"minutes_id": user.minutes_id, "tags": tags}

        @app.post("/tag/list", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.minutes.read")
        def listminutestags(user: MeetingMinutesTagList, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            return {"tags": self.MINUTES.list_tags(ip=ip, group_id=group_id)}

    def _register_agenda_item_routes(self) -> None:
        @app.post("/agenda-item/create", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def createagendaitem(user: AgendaItemCreate, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            agenda_item_id = self.MINUTES.add_agenda_item(
                ip=ip,
                minutes_id=minutes_id,
                group_id=group_id,
                sort_order=user.sort_order,
                title=user.title,
                content_html=user.content_html,
                presenter_id=self._to_user_uuid(ip=ip, raw_value=user.presenter_id, field_name="presenter_id"),
                actor_user_id=actor_user_id,
            )
            return {"agenda_item_id": self.minutes_id_cover.encode(agenda_item_id)}

        @app.post("/agenda-item/modify", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def modifyagendaitem(user: AgendaItemModify, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            agenda_item_id = self._require_minutes_uuid(ip=ip, raw_value=user.agenda_item_id, field_name="agenda_item_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            changes = self.MINUTES.modify_agenda_item(
                ip=ip,
                agenda_item_id=agenda_item_id,
                group_id=group_id,
                actor_user_id=actor_user_id,
                sort_order=user.sort_order,
                title=user.title,
                content_html=user.content_html,
                presenter_id=self._to_user_uuid(ip=ip, raw_value=user.presenter_id, field_name="presenter_id"),
            )
            return {"agenda_item_id": user.agenda_item_id, "changes": changes}

        @app.post("/agenda-item/delete", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def deleteagendaitem(user: AgendaItemDelete, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            agenda_item_id = self._require_minutes_uuid(ip=ip, raw_value=user.agenda_item_id, field_name="agenda_item_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            deleted = self.MINUTES.delete_agenda_item(
                ip=ip, agenda_item_id=agenda_item_id, group_id=group_id, actor_user_id=actor_user_id)
            return {"agenda_item_id": user.agenda_item_id, "deleted": bool(deleted)}

    def _register_participant_routes(self) -> None:
        @app.post("/participant/add", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def addparticipant(user: ParticipantAdd, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            participant_id = self.MINUTES.add_participant(
                ip=ip,
                minutes_id=minutes_id,
                group_id=group_id,
                role=user.role,
                actor_user_id=actor_user_id,
                user_id=self._to_user_uuid(ip=ip, raw_value=user.user_id, field_name="user_id"),
                display_name=user.display_name,
                presence=user.presence,
                attendance_mode=user.attendance_mode,
                presence_note=user.presence_note,
            )
            return {"participant_id": self.minutes_id_cover.encode(participant_id)}

        @app.post("/participant/modify", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def modifyparticipant(user: ParticipantModify, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            participant_id = self._require_minutes_uuid(ip=ip, raw_value=user.participant_id, field_name="participant_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            changes = self.MINUTES.modify_participant(
                ip=ip,
                participant_id=participant_id,
                group_id=group_id,
                actor_user_id=actor_user_id,
                role=user.role,
                display_name=user.display_name,
                presence=user.presence,
                attendance_mode=user.attendance_mode,
                presence_note=user.presence_note,
            )
            return {"participant_id": user.participant_id, "changes": changes}

        @app.post("/participant/remove", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def removeparticipant(user: ParticipantRemove, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            participant_id = self._require_minutes_uuid(ip=ip, raw_value=user.participant_id, field_name="participant_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            removed = self.MINUTES.remove_participant(
                ip=ip, participant_id=participant_id, group_id=group_id, actor_user_id=actor_user_id)
            return {"participant_id": user.participant_id, "removed": bool(removed)}

    def _register_attachment_routes(self) -> None:
        @app.post("/attachment/link", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.attachment.manage")
        def linkattachment(user: AttachmentLink, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            file_id = self._to_file_uuid(ip=ip, raw_value=user.file_id)
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            attachment_id = self.MINUTES.link_attachment(
                ip=ip,
                minutes_id=minutes_id,
                group_id=group_id,
                file_id=file_id,
                actor_user_id=actor_user_id,
                label=user.label,
            )
            return {"attachment_id": self.minutes_id_cover.encode(attachment_id)}

        @app.post("/attachment/unlink", dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions("group.minutes.attachment.manage")
        def unlinkattachment(user: AttachmentUnlink, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            attachment_id = self._require_minutes_uuid(ip=ip, raw_value=user.attachment_id, field_name="attachment_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            unlinked = self.MINUTES.unlink_attachment(
                ip=ip, attachment_id=attachment_id, group_id=group_id, actor_user_id=actor_user_id)
            return {"attachment_id": user.attachment_id, "unlinked": bool(unlinked)}

    def _register_export_routes(self) -> None:
        @app.post("/export/pdf", dependencies=[Depends(rate_limit(20, 5))])
        @RequiredGroupPermissions("group.minutes.read")
        def exportpdf(user: MeetingMinutesExportPdf, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)

            # Idempotens: azonos tartalomra a meglévő fájlt adja vissza (`cached: true`), nem csatol újat.
            file_id, cached = MinutesPdfExportService.export(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
            return JSONResponse({
                "minutes_id": user.minutes_id,
                "file_id": self.file_id_cover.encode(file_id),
                "cached": cached,
            })

    def _register_state_machine_routes(self) -> None:
        @app.post("/finalize", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.minutes.finalize")
        def finalizeminutes(user: MeetingMinutesFinalize, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            schema = self.MINUTES.finalize(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
            return {"minutes_id": user.minutes_id, "status": schema.status}

        @app.post("/witness/vote", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.minutes.approve")
        def castwitnessvote(user: WitnessVote, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            schema = self.MINUTES.cast_witness_vote(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id,
                decision=user.decision, reason=user.reason,
            )
            return {"minutes_id": user.minutes_id, "status": schema.status}

        @app.post("/revise", dependencies=[Depends(rate_limit(20, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def reviseminutes(user: MeetingMinutesRevise, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            new_minutes_id = self.MINUTES.revise(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
            return {
                "minutes_id": user.minutes_id,
                "new_minutes_id": self.minutes_id_cover.encode(new_minutes_id),
                # A másolt hitelesítők közül az időközben alkalmatlanná váltak (nem blokkol, csak jelez).
                "warnings": self._encode_witness_issues(
                    self.MINUTES.list_witness_issues(ip=ip, minutes_id=new_minutes_id, group_id=group_id)),
            }

        @app.post("/versions", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.minutes.read")
        def listminutesversions(user: MeetingMinutesVersions, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            versions = self.MINUTES.list_versions(ip=ip, minutes_id=minutes_id, group_id=group_id)
            version_payloads: list[dict[str, Any]] = [item.model_dump() for item in versions]
            return {"versions": [encode_minutes_payload(payload) for payload in version_payloads]}

        @app.post("/restore", dependencies=[Depends(rate_limit(20, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def restoreminutes(user: MeetingMinutesRestore, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            new_minutes_id = self.MINUTES.restore(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id)
            return {
                "minutes_id": user.minutes_id,
                "new_minutes_id": self.minutes_id_cover.encode(new_minutes_id),
                "warnings": self._encode_witness_issues(
                    self.MINUTES.list_witness_issues(ip=ip, minutes_id=new_minutes_id, group_id=group_id)),
            }

        @app.post("/recall", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.minutes.finalize")
        def recallminutes(user: MeetingMinutesRecall, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            schema = self.MINUTES.recall(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id,
                notify=user.notify)
            return {"minutes_id": user.minutes_id, "status": schema.status}

    def _register_witness_routes(self) -> None:
        @app.post("/witness/candidates", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def listwitnesscandidates(user: WitnessCandidates, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._to_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            candidates = self.MINUTES.list_witness_candidates(
                ip=ip, group_id=group_id, minutes_id=minutes_id, query=user.query, limit=user.limit)
            return {
                "minutes_id": user.minutes_id,
                "candidates": [
                    {
                        "user_id": self.user_id_cover.encode(candidate.user_id),
                        "username": candidate.username,
                        "full_name": candidate.full_name,
                        "participant_id": (
                            self.minutes_id_cover.encode(candidate.participant_id)
                            if candidate.participant_id is not None else None
                        ),
                        "participant_role": candidate.participant_role,
                    }
                    for candidate in candidates
                ],
            }

        @app.post("/minute-taker/candidates", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.read")
        def listminutetakercandidates(user: MinuteTakerCandidates, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._to_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            candidates = self.MINUTES.list_minute_taker_candidates(
                ip=ip, group_id=group_id, minutes_id=minutes_id, query=user.query, limit=user.limit)
            return {
                "candidates": [
                    {
                        "user_id": self.user_id_cover.encode(user_id),
                        "username": username,
                        "full_name": full_name,
                    }
                    for user_id, username, full_name in candidates
                ],
            }

        @app.post("/witness/pending/all", dependencies=[Depends(rate_limit(120, 2))])
        def listpendingwitnessminutesallgroups(user: WitnessPendingAll, request: Request):  # pyright: ignore[reportUnusedFunction]
            # Nincs group_id, ezért nem a csoport-dekorátor véd: a token ellenőrzése (AccessTokenUserID,
            # visszavonással együtt) után a LEKÉRDEZÉS csak azokat a csoportokat adja vissza, ahol a
            # hívó jelenleg is aktív tag `read` és `approve` joggal.
            ip = self._get_ip(request)
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            result = self.MINUTES.list_pending_witness_minutes_all_groups(
                ip=ip, user_id=actor_user_id, page_number=user.page_number, load_number=user.load_number)
            minutes_payloads: list[dict[str, Any]] = [item.model_dump() for item in result["minutes"]]
            return {
                "minutes": self._encode_pending_payloads(ip, minutes_payloads),
                "total_minutes": result["total_minutes"],
                "total_pages": result["total_pages"],
                "current_page": result["current_page"],
            }

        @app.post("/witness/pending", dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions("group.minutes.approve")
        def listpendingwitnessminutes(user: WitnessPending, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            result = self.MINUTES.list_pending_witness_minutes(
                ip=ip, group_id=group_id, user_id=actor_user_id,
                page_number=user.page_number, load_number=user.load_number)
            minutes_payloads: list[dict[str, Any]] = [item.model_dump() for item in result["minutes"]]
            return {
                "minutes": self._encode_pending_payloads(ip, minutes_payloads),
                "total_minutes": result["total_minutes"],
                "total_pages": result["total_pages"],
                "current_page": result["current_page"],
            }

    def _register_import_routes(self) -> None:
        @app.post("/import/analyze", dependencies=[Depends(rate_limit(10, 30))])
        @RequiredGroupPermissions("group.minutes.create")
        def analyzeimport(user: MeetingMinutesImportAnalyze, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            file_id = self._to_file_uuid(ip=ip, raw_value=user.file_id)
            proposal = MinutesImportService.analyze(ip=ip, group_id=group_id, file_id=file_id)
            return {"proposal": proposal.model_dump()}

        @app.post("/import/confirm", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.minutes.create")
        def confirmimport(user: MeetingMinutesImportConfirm, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            minute_taker_id = self._require_user_uuid(
                ip=ip, raw_value=user.minute_taker_id, field_name="minute_taker_id")

            # A résztvevő-szabályokat még a jegyzőkönyv létrehozása ELŐTT ellenőrizzük, hogy egy
            # alkalmatlan hitelesítő ne hagyjon félig felépített jegyzőkönyvet maga után.
            for participant in user.participants:
                self.MINUTES.ensure_participant_allowed(
                    ip=ip, group_id=group_id, role=participant.role,
                    user_id=self._to_user_uuid(ip=ip, raw_value=participant.user_id, field_name="user_id"),
                    minute_taker_id=minute_taker_id,
                )
            minutes_id = self.MINUTES.create(
                ip=ip, group_id=group_id, subject=user.subject, meeting_date=user.meeting_date,
                actor_user_id=actor_user_id, location=user.location,
                calendar_event_id=self._to_calendar_event_uuid(ip=ip, raw_value=user.calendar_event_id),
                minute_taker_id=minute_taker_id,
            )
            for agenda_item in user.agenda_items:
                self.MINUTES.add_agenda_item(
                    ip=ip, minutes_id=minutes_id, group_id=group_id, sort_order=agenda_item.sort_order,
                    title=agenda_item.title, actor_user_id=actor_user_id,
                    content_html=PlainTextToRichTextHtml(agenda_item.content),
                    presenter_id=self._to_user_uuid(
                        ip=ip, raw_value=agenda_item.presenter_id, field_name="presenter_id"),
                )
            for participant in user.participants:
                self.MINUTES.add_participant(
                    ip=ip, minutes_id=minutes_id, group_id=group_id, role=participant.role,
                    actor_user_id=actor_user_id,
                    user_id=self._to_user_uuid(ip=ip, raw_value=participant.user_id, field_name="user_id"),
                    display_name=participant.display_name,
                )
            if user.source_file_id is not None:
                source_file_id = self._to_file_uuid(
                    ip=ip, raw_value=user.source_file_id, field_name="source_file_id")
                self.MINUTES.link_attachment(
                    ip=ip, minutes_id=minutes_id, group_id=group_id, file_id=source_file_id,
                    actor_user_id=actor_user_id, label="Importált forrásdokumentum",
                )
            return {"minutes_id": self.minutes_id_cover.encode(minutes_id)}

    def _register_task_calendar_routes(self) -> None:
        @app.post("/participant/calendar-candidates", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def getcalendarattendancecandidates(  # pyright: ignore[reportUnusedFunction]
            user: ParticipantCalendarCandidates, request: Request,
        ):
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            event_id = self._to_calendar_event_uuid(ip=ip, raw_value=user.calendar_event_id)
            candidates = self.MINUTES.get_calendar_attendance_candidates(
                ip=ip, minutes_id=minutes_id, group_id=group_id, event_id=event_id)
            return {
                "minutes_id": user.minutes_id,
                "candidates": [
                    serialize_attendance_candidate(candidate, self.user_id_cover.encode(candidate.user_id))
                    for candidate in candidates
                ],
            }

        @app.post("/participant/confirm-from-event", dependencies=[Depends(rate_limit(20, 5))])
        @RequiredGroupPermissions("group.minutes.modify")
        def confirmparticipantsfromevent(  # pyright: ignore[reportUnusedFunction]
            user: ParticipantConfirmFromEvent, request: Request,
        ):
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            minutes_id = self._require_minutes_uuid(ip=ip, raw_value=user.minutes_id, field_name="minutes_id")
            actor_user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            selected_user_ids = [
                self._to_user_uuid(ip=ip, raw_value=raw_id, field_name="selected_user_ids")
                for raw_id in user.selected_user_ids
            ]
            selections = [
                EventParticipantSelection(
                    user_id=self._require_user_uuid(ip=ip, raw_value=item.user_id, field_name="participants.user_id"),
                    role=item.role,
                    presence=item.presence,
                    attendance_mode=item.attendance_mode,
                    presence_note=item.presence_note,
                )
                for item in user.participants
            ]
            new_participant_ids = self.MINUTES.confirm_participants_from_event(
                ip=ip, minutes_id=minutes_id, group_id=group_id, actor_user_id=actor_user_id,
                selected_user_ids=[uid for uid in selected_user_ids if uid is not None],
                selections=selections,
            )
            return {
                "minutes_id": user.minutes_id,
                "participant_ids": [self.minutes_id_cover.encode(pid) for pid in new_participant_ids],
            }

    def _register_mention_routes(self) -> None:
        @app.post("/mentions/search-users", dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions("group.minutes.read")
        def searchmentionusers(user: MentionSearchUsers, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = self._get_ip(request)
            group_id = self._require_group_uuid(ip=ip, raw_value=user.group_id)
            results = self.MINUTES.search_mention_users(
                ip=ip, group_id=group_id, query=user.query, limit=user.limit)
            return {
                "users": [
                    {
                        "user_id": self.user_id_cover.encode(user_id),
                        "username": username,
                        "full_name": full_name,
                    }
                    for user_id, username, full_name in results
                ],
            }


Minutes_API()
