"""
Import all model modules so SQLAlchemy sees every mapped class.
"""

from . import (
    user_model,
    role_model,
    role_permission_model,
    permission_model,
    oauthclient_model,
    oauth_access_tokens_model,
    oauth_refresh_tokens_model,
    forget_password_tokens_model,
    telegram_link_tokens_model,
    devices_model,
)

__all__ = [
    "user_model",
    "role_model",
    "role_permission_model",
    "permission_model",
    "oauthclient_model",
    "oauth_access_tokens_model",
    "oauth_refresh_tokens_model",
    "forget_password_tokens_model",
    "telegram_link_tokens_model",
    "devices_model",
]
