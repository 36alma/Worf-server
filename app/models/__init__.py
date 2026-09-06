"""
Import model modules grouped by feature so SQLAlchemy sees every mapped class.
"""

from .auth import (
    devices_model,
    email_verification_tokens_model,
    forget_password_tokens_model,
    multifactorauthentication_email_code_model,
    oauth_access_tokens_model,
    oauth_refresh_tokens_model,
    oauthclient_model,
    twofa_tokens_model,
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
    notification_logs_model,
    notification_preferences_model,
    push_tokens_model,
)
from .permissions import (
    permission_model,
    permission_tags_model,
    role_model,
    role_permission_model,
)
from .post import post_category, post_model
from .security import banned_ip_model, locked_users_model
from .security.account_security_logs_model import account_security_logs_model
from .task import task_category, task_comment_model, task_history_model, task_model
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
from .task.task_sprint import TaskSprintModel
__all__ = [
    "devices_model",
    "email_verification_tokens_model",
    "forget_password_tokens_model",
    "multifactorauthentication_email_code_model",
    "oauth_access_tokens_model",
    "oauth_refresh_tokens_model",
    "oauthclient_model",
    "twofa_tokens_model",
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
    "notification_logs_model",
    "notification_preferences_model",
    "push_tokens_model",
    "permission_model",
    "permission_tags_model",
    "role_model",
    "role_permission_model",
    "post_category",
    "post_model",
    "banned_ip_model",
    "locked_users_model",
    "account_security_logs_model",
    "task_category",
    "task_comment_model",
    "task_history_model",
    "task_model",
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
    "TaskSprintModel"
]
