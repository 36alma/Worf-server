from pydantic import BaseModel


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    # csak `safe_device` belépésnél, egyszer: a kliens tárolja és küldi vissza a következő belépéskor
    device_token: str | None = None


class ForgetPasswordResponse(BaseModel):
    message: str


class ResetPasswordResponse(BaseModel):
    message: str


class RegisterResponse(BaseModel):
    message: str


class GetNewAccessTokenResponse(BaseModel):
    access_token: str
    refresh_token: str


class MultiFactorAuthenticationEmailResponse(BaseModel):
    message: str


class UserLogoutResponse(BaseModel):
    message: str
