"""
Import all model modules so SQLAlchemy sees every mapped class.
"""

from . import (
    devices_model,
    oauth_access_tokens_model,
    oauth_refresh_tokens_model,
    oauthclient_model,
    forget_password_tokens_model,
    telegram_link_tokens_model,
    user_model,
    role_model,
    role_permission_model,
    permission_model,
    permission_tags_model,
    group_permissions_model,
    group_roles_model,
    group_members_models,
    groups_model,
    notification_logs_model,
    notification_preferences_model,
    push_tokens_model,
    twofa_model,
    mail_log_model,
)

__all__ = [
    "devices_model",
    "oauth_access_tokens_model",
    "oauth_refresh_tokens_model",
    "oauthclient_model",
    "forget_password_tokens_model",
    "telegram_link_tokens_model",
    "user_model",
    "role_model",
    "role_permission_model",
    "permission_model",
    "permission_tags_model",
    "group_permissions_model",
    "group_roles_model",
    "group_members_models",
    "groups_model",
    "notification_logs_model",
    "notification_preferences_model",
    "push_tokens_model",
    "twofa_model",
    "mail_log_model",
]
