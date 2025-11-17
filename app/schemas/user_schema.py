from typing import Optional

from pydantic import BaseModel

class User(BaseModel):
    username: str
    password : str
    fullname : str
    email: str

class UserLogin(BaseModel):
    grant_type : str
    client_id : str
    client_secret: str
    email: str
    password: str
    scope: str

class UserForgetPassword(BaseModel):
    email: str

class UserForgetPassword_SP(BaseModel):
    token: str
    newpassword: str
    newpassword_rep: str

class UserAccessToken(BaseModel):
    grant_type: str
    refresh_token: str
    client_id: str
    client_secret: str
    scope: str


class UserResponse(BaseModel):
    id: str
    username: str
    email: str
    full_name: Optional[str] = None


class PasswordResetTokenResponse(BaseModel):
    message: str
    reset_token: str


class MessageResponse(BaseModel):
    message: str


class TokenResponse(BaseModel):
    token_type: str
    access_token: str
    expires_in: int
    refresh_token: str
    scope: str
