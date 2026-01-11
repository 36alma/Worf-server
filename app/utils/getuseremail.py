from db.session import SessionLocal
from models import user_model
import uuid
from core import logger


class GetUserEmail():
    def __init__(self, user_id: str | uuid.UUID | list[str | uuid.UUID]) -> None:
        self.user_id = user_id
        logger.debug(True, f"USER_ID:{self.user_id} TYPES:{type(self.user_id)}")

    def __call__(self) -> str | None | list[str]:
        """
        Return the recipient email(s) for the provided user id(s).

        - Single id -> single email string.
        - List of ids -> list of email strings (skips inactive/missing users).
        - On failure or no active users -> None.
        """
        if isinstance(self.user_id, (str, uuid.UUID)):
            return self.__get_user_email(str(self.user_id))
        if isinstance(self.user_id, list):  # pyright: ignore[reportUnnecessaryIsInstance]
            return self.__multi_get_user_email()
        return None

    def __get_user_email(self, user_id: str) -> str | None:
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

    def __multi_get_user_email(self):
        emails: list[str] = []
        for user_id in self.user_id:
            email = self.__get_user_email(str(user_id))
            if isinstance(email, str):
                emails.append(email)
            else:
                continue
        if len(emails) != 0:
            return emails
        else:
            return None
