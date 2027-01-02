from pydantic import BaseModel, ConfigDict, Field, field_validator, EmailStr, ValidationInfo
from typing import Literal, Optional
from core.logger import logger
from services.auth.auth_utils import PasswordPolicy, isValidUUIDv7
from schemas.IN.bearer import Bearer


class Base(BaseModel):
    # SECURITY (defense-in-depth): ismeretlen mezők tiltása a bemeneten.
    model_config = ConfigDict(extra="forbid")

    content_type: str = Field(default="application/json", alias="content-type")
    grant_type: str = Field(default="password", alias="grant_type")
    client_id: str  # UUIDV7
    client_secret: str  # UUIDV7
    device_type: str

    @field_validator('client_id')
    @classmethod
    def send_client_id_validator(cls, v: str) -> str:
        client_id_status = isValidUUIDv7(v)
        if client_id_status:
            return v
        else:
            logger.auth(False, {"schema": cls.__name__}, "Client_id is not valid.")
            raise ValueError(f"Client_id: {v} is not valid.")

    @field_validator('client_secret')
    @classmethod
    def send_client_secret_validator(cls, v: str) -> str:
        client_id_status = isValidUUIDv7(v)
        if client_id_status:
            return v
        else:
            logger.auth(False, {"schema": cls.__name__}, "Client_secret is not valid.")
            raise ValueError(f"Client_id: {v} is not valid.")


class User(Base):
    password: str
    fullname: str
    email: EmailStr

    @field_validator('password')
    @classmethod
    def send_password_policy(cls, v: str, info: ValidationInfo) -> str:
        password_policy = PasswordPolicy(v)
        if len(password_policy) == 0:
            return v
        else:
            logger.auth(
                False,
                {"schema": "Register"},
                "A megadott jelszó nem felel meg a jelszópolitikának.")
            raise ValueError(f"{password_policy}")


class UserLogin(Base):
    email: EmailStr
    password: str
    redirect: str | None = None
    safe_device: bool = False
    device_token: str | None = None
    device_name: Optional[str] = Field(default=None, max_length=100)


class UserForgetPassword(Base):
    email: EmailStr


class UserResetPassword(BaseModel):
    reset_token: str
    newpassword: str
    newpassword_rep: str

    @field_validator('newpassword')
    @classmethod
    def send_newpassword_policy(cls, v: str, info: ValidationInfo) -> str:
        password_policy = PasswordPolicy(v)
        if len(password_policy) == 0:
            return v
        else:
            logger.auth(
                False,
                {"schema": "ResetPassword"},
                "A megadott jelszó nem felel meg a jelszópolitikának.")
            raise ValueError(f"{password_policy}")

    @field_validator('newpassword_rep')
    @classmethod
    def send_newpassword_rep_policy(cls, v: str, info: ValidationInfo) -> str:
        password_policy = PasswordPolicy(v)
        if len(password_policy) == 0:
            return v
        else:
            logger.auth(
                False,
                {"schema": "ResetPassword"},
                "A megadott jelszó nem felel meg a jelszópolitikának.")
            raise ValueError(f"{password_policy}")


class UserTokenCreate(Base):
    refresh_token: str
    scopes: list[str]


class UserRefreshTokenDelete(Bearer):
    pass


class UserTotpAuthentication(Base):
    multi_factor_token: str = Field(alias="multi_factor_token")
    totp_number: str


class UserMultiFactorAuthentication(Base):
    multi_factor_token: str = Field(alias="multi_factor_token")
    multi_factor_type: Literal["totp", "email"] = Field(alias="multi_factor_type", default="totp")
    totp_number: Optional[str] = Field(alias="totp_number", default=None)
    email_code: Optional[str] = Field(alias="email_code", default=None)
    # TOTP-s fióknál a hitelesítő app helyett egy egyszer használható tartalék kód
    backup_code: Optional[str] = Field(default=None, max_length=32)
    safe_device: bool = Field(alias="safe_device", default=False)
    device_token: Optional[str] = None
    device_name: Optional[str] = Field(default=None, max_length=100)


class UserLogout(Base):
    access_token: str = Field(alias="access_token")
    refresh_token: str = Field(alias="refresh_token")


class UserVerifyEmail(Base):
    email_verification_token: str = Field(alias="email_verification_token")


class UserPre(Bearer):
    limit: int = Field(default=20, ge=1, le=200)  # SECURITY FIX: VULN-010


class UserData(Bearer):
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    is_2fa_enable: Optional[bool] = None
    totp_type: Optional[Literal["totp", "email"]] = None
    telegram_id: Optional[int] = None


class UserEditProfil(UserData):
    newpassword: Optional[str] = None
    newpassword_rep: Optional[str] = None
    # jelszó-, e-mail-cím- és 2FA-módosításhoz kötelező
    current_password: Optional[str] = Field(default=None, max_length=256)
    # bekapcsolt 2FA mellett a 2FA és az e-mail-cím módosításához a mostani faktor kódja (TOTP, tartalék vagy emailes kód)
    code: Optional[str] = Field(default=None, max_length=32)

    @field_validator('newpassword')
    @classmethod
    def send_newpassword_policy(cls, v: str, info: ValidationInfo) -> str:
        password_policy = PasswordPolicy(v)
        if len(password_policy) == 0:
            return v
        else:
            logger.auth(
                False,
                {"schema": "ResetPassword"},
                "A megadott jelszó nem felel meg a jelszópolitikának.")
            raise ValueError(f"{password_policy}")

    @field_validator('newpassword_rep')
    @classmethod
    def send_newpassword_rep_policy(cls, v: str, info: ValidationInfo) -> str:
        password_policy = PasswordPolicy(v)
        if len(password_policy) == 0:
            return v
        else:
            logger.auth(
                False,
                {"schema": "ResetPassword"},
                "A megadott jelszó nem felel meg a jelszópolitikának.")
            raise ValueError(f"{password_policy}")


class UserEditProfileAdmin(UserData):
    user_id: str
    password: Optional[str] = None
    is_active: Optional[bool] = None
    email_verified: Optional[bool] = None
    role_id: Optional[str] = None
    # más felhasználó 2FA-jának kikapcsolásához a kérő admin aktuális hitelesítő kódja
    totp: Optional[str] = Field(default=None, pattern=r"^[0-9]{6}$")


class GetUserEditProfilAdmin(Bearer):
    user_id: str


class GetUserProfil(Bearer):
    pass


class GetUserPermission(Bearer):
    pass


class DeleteUser(Bearer):
    """Admin felhasználó törlési kérés."""

    user_id: str = Field(
        ...,
        description="A törlendő felhasználó titkosított azonosítója.",
        examples=["enc_user_id_example"],
    )


class CreateUserAdmin(UserData):
    """Admin felhasználó létrehozási kérés."""

    password: str
    is_active: Optional[bool] = None
    email_verified: Optional[bool] = None
    role_id: Optional[str] = None
