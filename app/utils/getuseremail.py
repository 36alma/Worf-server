from jinja2.runtime import str_join
from db.session import SessionLocal
from models import user_model
import uuid
from core import logger
class GetUserEmail():
    def __init__(self,user_id:str|list[str]) -> None:
        self.user_id = user_id
        logger.debug(True,f"GETUSEREMAI_INIT:{self.user_id}")

    def __call__(self) -> None|list[str]:
        if type(self.user_id) == str:  # pyright: ignore[reportUnnecessaryComparison]
            email = self.__get_user_email(self.user_id)
            if isinstance(email,str):
                return [email]
        if type(self.user_id) == list[uuid.UUID]:
            return self.__multi_get_user_email() 


    def __get_user_email(self,user_id:str) -> str|None:
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
            if db_user:
                if db_user.is_active == True:
                    email = str(db_user.email)
                    return email
                else:
                    return None
            else:
                return None

    def __multi_get_user_email(self) -> list[str]|None:
        emails:list[str] = []
        for user_id in self.user_id:
            email = self.__get_user_email(str(user_id))
            if type(email) == str:
                emails.append(email)
            else:
                continue
        if len(emails) != 0:
            return emails
        else:
            return None