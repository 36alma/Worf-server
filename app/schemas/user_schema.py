from pydantic import BaseModel

class User(BaseModel):
    username: str
    password : str
    fullname : str
    email: str

class UserLogin(BaseModel):
    email: str
    password: str
    
class UserForgetPassword(BaseModel):
    email: str

class UserForgetPassword_SP(BaseModel):
    token: str
    newpassword: str
    newpassword_rep: str

