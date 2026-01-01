from db.session import SessionLocal
from models import user_model
import random
class UserNameCreate():
    def __init__(self, fullname:str) -> None:
        self.fullname = fullname
    def __str__(self) -> str:
        while True:
            self.username = self.__create_username()
            if self.__username_unique():
                break
            else:
                continue
        return self.username
    def __create_username(self) -> str:
        return self.fullname.lower().replace(" ","").strip() + str(random.randint(1000,9999))
    def __username_unique(self) -> bool:
        with SessionLocal() as session:
            username_unique = session.query(user_model.User).filter(user_model.User.username == self.username).first()
            if username_unique:
                return False
            else:
                return True
