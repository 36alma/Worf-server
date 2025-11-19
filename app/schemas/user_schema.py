from datetime import datetime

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
    client_name:str
    scope: str
