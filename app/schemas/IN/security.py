import ipaddress
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from schemas.IN.bearer import Bearer


class _FreshTotp(Bearer):
    totp: str = Field(pattern=r"^[0-9]{6}$")


class _Page(Bearer):
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=100_000)


class GdprExportRequest(Bearer):
    pass


class LockList(_Page):
    pass


class BanList(_Page):
    pass


class LockAccount(_FreshTotp):
    user_id: str = Field(max_length=256)
    reason: Literal["incident", "abuse", "compromised", "other"]
    # None: feloldásig
    hours: int | None = Field(default=None, ge=1, le=24 * 90)


class UnlockAccount(_FreshTotp):
    user_id: str = Field(max_length=256)


def _valid_ip(value: str) -> None:
    ipaddress.ip_address(value)


class BanIP(_FreshTotp):
    ip: str = Field(max_length=45)
    reason: Literal["incident", "abuse", "brute_force", "other"]
    days: int = Field(ge=1, le=90)

    @model_validator(mode="after")
    def _check(self) -> Self:
        _valid_ip(self.ip)
        return self


class UnbanIP(_FreshTotp):
    ban_id: UUID | None = None
    ip: str | None = Field(default=None, max_length=45)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.ban_id is None) == (self.ip is None):
            raise ValueError("ban_id és ip közül pontosan az egyik adható meg")
        if self.ip is not None:
            _valid_ip(self.ip)
        return self


class MySessions(Bearer):
    pass


class _FreshAuth(Bearer):
    password: str = Field(max_length=256)


class RevokeSession(_FreshAuth):
    session_id: UUID


class RevokeAllSessions(_FreshAuth):
    # a mostani munkamenet megmarad
    keep_current: bool = True


class MfaEmailCode(_FreshAuth):
    pass


class MfaConfirm(Bearer):
    code: str = Field(max_length=16)


class AdminSessions(_FreshTotp):
    user_id: str = Field(max_length=256)
    reason: Literal["incident", "abuse", "user_request", "other"]


class AdminRevokeSessions(_FreshTotp):
    user_id: str = Field(max_length=256)
    # None: minden munkamenet
    session_id: UUID | None = None


class GenerateBackupCodes(_FreshTotp):
    password: str = Field(max_length=256)


class BackupCodeStatus(Bearer):
    pass
