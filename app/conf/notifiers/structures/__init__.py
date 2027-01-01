from conf.notifiers.structures.auth.login import LoginNotifier
from conf.notifiers.structures.auth.register import RegisterNotifier
from conf.notifiers.structures.auth.newdevice import NewDevice
from conf.notifiers.structures.auth.email_mfa import EmailMFA
from conf.notifiers.structures.auth.email_verify import EmailVerify
from conf.notifiers.structures.auth.forget_password import ForgetPasswordNotifier
from conf.notifiers.structures.auth.reset_password import ResetPassword
from conf.notifiers.structures.auth.resend_email_verification import ResendEmailVerification
from conf.notifiers.structures.auth.already_registered import AlreadyRegisteredNotifier
from conf.notifiers.structures.auth.admin_register import AdminRegisterNotifier
from conf.notifiers.structures.auth.account_locked import AccountLockedNotifier
from conf.notifiers.structures.auth.admin_account_change import AdminAccountChangeNotifier
from conf.notifiers.structures.auth.security_notice import SecurityNoticeNotifier
from conf.notifiers.structures.auth.telegram_connected import TelegramConnectedNotifier
from conf.notifiers.structures.auth.telegram_disconnected import TelegramDisconnectedNotifier
from conf.notifiers.structures.event import EventDateModified, EventDeleted, EventInvitationReceived, EventModified
from conf.notifiers.structures.post import (
    PostCommentCreated,
    PostCreated,
    PostReviewDecided,
    PostReviewRequested,
)
from conf.notifiers.structures.post.global_post_created import GlobalPostCreated
from conf.notifiers.structures.group.createaddusertogroup import CreateAddUserToGroup
from conf.notifiers.structures.group.user_removed_from_group import UserRemovedFromGroup
from conf.notifiers.structures.group.newgroupeventincalendar import NewGroupEventInCalendar
from conf.notifiers.structures.group.newtaskassigned import NewTaskAssigned
from conf.notifiers.structures.group.taskstatuschanged import TaskStatusChanged
from conf.notifiers.structures.group.taskprioritychanged import TaskPriorityChanged
from conf.notifiers.structures.group.taskdueatchanged import TaskDueAtChanged
from conf.notifiers.structures.group.taskdone import TaskDone
from conf.notifiers.structures.group.tasknewcomment import TaskNewComment
from conf.notifiers.structures.group.taskdeleted import TaskDeleted
from conf.notifiers.structures.minutes.minutes_finalized import MinutesFinalized
from conf.notifiers.structures.minutes.minutes_approved import MinutesApproved
from conf.notifiers.structures.minutes.minutes_rejected import MinutesRejected
from conf.notifiers.structures.minutes.minutes_recalled import MinutesRecalled
from conf.notifiers.structures.minutes.mention import UserMentionedInMinutes
from conf.notifiers.structures.poll.poll_activated import PollActivated
from conf.notifiers.structures.poll.poll_closed import PollClosed
from conf.notifiers.structures.poll.vote_token_issued import VoteTokenIssued
__all__ = [
    "LoginNotifier",
    "RegisterNotifier",
    "NewDevice",
    "EmailMFA",
    "EmailVerify",
    "ForgetPasswordNotifier",
    "ResetPassword",
    "ResendEmailVerification",
    "AlreadyRegisteredNotifier",
    "AdminRegisterNotifier",
    "AccountLockedNotifier",
    "AdminAccountChangeNotifier",
    "SecurityNoticeNotifier",
    "TelegramConnectedNotifier",
    "TelegramDisconnectedNotifier",
    "EventDateModified",
    "EventDeleted",
    "EventModified",
    "EventInvitationReceived",
    "PostCreated",
    "PostCommentCreated",
    "PostReviewRequested",
    "PostReviewDecided",
    "GlobalPostCreated",
    "UserRemovedFromGroup",
    "CreateAddUserToGroup",
    "NewGroupEventInCalendar",
    "NewTaskAssigned",
    "TaskStatusChanged",
    "TaskPriorityChanged",
    "TaskDueAtChanged",
    "TaskDone",
    "TaskNewComment",
    "TaskDeleted",
    "MinutesFinalized",
    "MinutesApproved",
    "MinutesRejected",
    "MinutesRecalled",
    "UserMentionedInMinutes",
    "PollActivated",
    "PollClosed",
    "VoteTokenIssued"]
MessageOfType = [
    LoginNotifier,
    RegisterNotifier,
    NewDevice,
    EmailMFA,
    EmailVerify,
    ForgetPasswordNotifier,
    ResetPassword,
    ResendEmailVerification,
    AlreadyRegisteredNotifier,
    AdminRegisterNotifier,
    AccountLockedNotifier,
    AdminAccountChangeNotifier,
    SecurityNoticeNotifier,
    TelegramConnectedNotifier,
    TelegramDisconnectedNotifier,
    EventDateModified,
    EventDeleted,
    EventModified,
    EventInvitationReceived,
    PostCreated,
    PostCommentCreated,
    PostReviewRequested,
    PostReviewDecided,
    GlobalPostCreated,
    UserRemovedFromGroup,
    CreateAddUserToGroup,
    NewGroupEventInCalendar,
    NewTaskAssigned,
    TaskStatusChanged,
    TaskPriorityChanged,
    TaskDueAtChanged,
    TaskDone,
    TaskNewComment,
    TaskDeleted,
    MinutesFinalized,
    MinutesApproved,
    MinutesRejected,
    MinutesRecalled,
    UserMentionedInMinutes,
    PollActivated,
    PollClosed,
    VoteTokenIssued]
