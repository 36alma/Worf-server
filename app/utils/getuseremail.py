from db.session import SessionLocal
from models import user_model
import uuid


class GetUserEmail():
    def __init__(self, user_id: uuid.UUID | list[uuid.UUID]) -> None:
        self.user_id = user_id

    def __call__(self) -> None | list[str]:
        if isinstance(self.user_id, uuid.UUID):  # pyright: ignore[reportUnnecessaryComparison]
            email = self.__get_user_email(self.user_id)
            if isinstance(email, str):
                return [email]
        if isinstance(self.user_id, list[uuid.UUID]):
            return self.__multi_get_user_email()
        return None

    def __get_user_email(self, user_id: uuid.UUID) -> str | None:
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
            if db_user:
                if db_user.is_active == True:
                    return db_user.email
                else:
                    return None
            else:
                return None

    def __multi_get_user_email(self) -> list[str] | None:
        emails: list[str] = []
        if isinstance(self.user_id, list):
            for user_id in self.user_id:
                email = self.__get_user_email(user_id)
                if isinstance(email, str):
                    emails.append(email)
                else:
                    continue
            if len(emails) != 0:
                return emails
            else:
                return None
