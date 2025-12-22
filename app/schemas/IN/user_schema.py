from pydantic import BaseModel,Field

class Bearer(BaseModel):
    Bearer: str | None = Field(alias="Bearer")
    content_type: str = Field(default="application/json", alias="content-type")

class User(BaseModel):
    password : str
    fullname : str
    email: str

class UserLogin(BaseModel):
    grant_type : str
    client_id : str
    client_secret: str
    email: str
    password: str
    redirect: str
    device_type: str
    safe_device: bool
    device_token: str
class UserForgetPassword(BaseModel):
    email: str

class UserResetPassword(BaseModel):
    token: str
    newpassword: str
    newpassword_rep: str

class UserAccessTokenCreate(Bearer):
    scope:str

class UserRefreshTokenDelete(Bearer):
    pass
