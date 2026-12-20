from db.session import SessionLocal
from models import user_model
from utils import Emailcheck
from uuid import UUID
from core import UserNotFoundError, UserIsInactive
from core.logger import pii


class GetUserIDFromEmail():
    def __new__(cls, email: str) -> UUID | None:  # type: ignore[misc]
        if Emailcheck(email):
            with SessionLocal() as Session:
                db_user = Session.query(
                    user_model.User).filter(
                    user_model.User.email == email).first()
                if db_user:
                    if db_user.is_active:
                        return db_user.id
                    else:
                        raise UserIsInactive(
                            message="A felhasználó inaktív a felhasználói azonosító lekérése során.",
                            extra={})
                else:
                    raise UserNotFoundError(message="A felhasználó nem található az e-mail alapján.", extra={"email": pii(email)})
