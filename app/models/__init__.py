"""
Import model modules grouped by feature so SQLAlchemy sees every mapped class.
"""

from . import system_state_model

from .auth import (
    devices_model,
    email_change_reverts_model,
    email_verification_tokens_model,
    forget_password_tokens_model,
    multifactorauthentication_email_code_model,
    oauth_access_tokens_model,
    oauth_refresh_tokens_model,
    oauthclient_model,
    twofa_tokens_model,
    totp_backup_codes_model,
)
from .calendar import (
    event_attendance_audit_model,
    event_attendance_model,
    event_invitation_model,
    event_rsvp_model,
    group_calendar_event_model,
    group_calendar_model,
    personal_calendar_event_model,
    personal_calendar_model,
)
from .group import (
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    group_roles_model,
    group_task_model,
    groups_model,
)
from .notification import (
    mail_log_model,
    notification_inbox_model,
    notification_logs_model,
    notification_opt_out_model,
    push_tokens_model,
)
from .notification.notification_channel_enum import NotificationChannel
from .notification.notification_inbox_model import InboxActionStatus, NotificationInboxItem
from .notification.notification_opt_out_model import NotificationOptOut
from .permissions import (
    permission_model,
    permission_tags_model,
    role_model,
    role_permission_model,
)
from .post import post_category, post_comment, post_link, post_model, post_read, post_review, post_revision, post_tag
from .security import banned_ip_model, locked_users_model
from .security.account_security_logs_model import account_security_logs_model
from .task import task_category, task_comment_model, task_history_model, task_model
from .minutes import (
    meeting_agenda_item_model,
    meeting_attachment_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_minutes_tag_model,
    meeting_participant_model,
)
from .user import user_model
from .files.files import Files
from .files.folders import Folders
from .files.file_group_shares import FileGroupSharesModel
from .files.files_shares import FileSharesModel
from .files.folder_shares import FolderSharesModel
from .files.folder_group_shares import FolderGroupSharesModel
from .files.files_audit_logs import FileAuditLog
from .files.files_audit_metadata import FileAuditMetadata
from .files.file_share_links import FileShareLink
from .files.file_stars import FileStarModel
from .telegram.telegram_link_token import TelegramLinkToken
from .task.task_sprint import SprintStatus, TaskSprintModel
from .minutes.meeting_minutes_model import MeetingMinutes, MeetingMinutesStatus
from .minutes.meeting_agenda_item_model import MeetingAgendaItem
from .minutes.meeting_participant_model import (
    MeetingParticipant,
    MeetingParticipantApprovalStatus,
    MeetingParticipantAttendanceMode,
    MeetingParticipantPresence,
    MeetingParticipantRole,
)
from .minutes.meeting_attachment_model import MeetingAttachment
from .minutes.meeting_minutes_tag_model import MeetingMinutesTag
from .minutes.meeting_minutes_history_model import (
    MeetingMinutesHistory,
    MeetingMinutesHistoryActionType,
)
from .poll.poll import Poll, PollStatus
from .poll.poll_options import PollOption
from .vote.vote import Vote
from .vote.vote_participation import VoteParticipation
from .vote.vote_token import VoteToken
__all__ = [
    "devices_model",
    "system_state_model",
    "email_change_reverts_model",
    "email_verification_tokens_model",
    "forget_password_tokens_model",
    "multifactorauthentication_email_code_model",
    "oauth_access_tokens_model",
    "oauth_refresh_tokens_model",
    "oauthclient_model",
    "twofa_tokens_model",
    "totp_backup_codes_model",
    "event_attendance_audit_model",
    "event_attendance_model",
    "event_invitation_model",
    "event_rsvp_model",
    "group_calendar_event_model",
    "group_calendar_model",
    "personal_calendar_event_model",
    "personal_calendar_model",
    "group_members_models",
    "group_permissions_model",
    "group_role_permission_model",
    "group_roles_model",
    "group_task_model",
    "groups_model",
    "mail_log_model",
    "notification_inbox_model",
    "notification_logs_model",
    "notification_opt_out_model",
    "push_tokens_model",
    "permission_model",
    "permission_tags_model",
    "role_model",
    "role_permission_model",
    "post_category",
    "post_comment",
    "post_link",
    "post_model",
    "post_read",
    "post_review",
    "post_revision",
    "post_tag",
    "banned_ip_model",
    "locked_users_model",
    "account_security_logs_model",
    "task_category",
    "task_comment_model",
    "task_history_model",
    "task_model",
    "meeting_agenda_item_model",
    "meeting_attachment_model",
    "meeting_minutes_history_model",
    "meeting_minutes_model",
    "meeting_minutes_tag_model",
    "meeting_participant_model",
    "user_model",
    "Files",
    "Folders",
    "FileGroupSharesModel",
    "FileSharesModel",
    "FolderSharesModel",
    "FolderGroupSharesModel",
    "FileAuditLog",
    "FileAuditMetadata",
    "FileShareLink",
    "FileStarModel",
    "TelegramLinkToken",
    "TaskSprintModel",
    "SprintStatus",
    "MeetingMinutes",
    "MeetingMinutesStatus",
    "MeetingAgendaItem",
    "MeetingParticipant",
    "MeetingParticipantRole",
    "MeetingParticipantApprovalStatus",
    "MeetingParticipantAttendanceMode",
    "MeetingParticipantPresence",
    "MeetingAttachment",
    "MeetingMinutesTag",
    "MeetingMinutesHistory",
    "MeetingMinutesHistoryActionType",
    "NotificationChannel",
    "NotificationOptOut",
    "NotificationInboxItem",
    "InboxActionStatus",
    "Poll",
    "PollStatus",
    "PollOption",
    "Vote",
    "VoteParticipation",
    "VoteToken",
]
