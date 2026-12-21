from db.session import SessionLocal
from models import user_model
from core import UserNotFoundError
from uuid import UUID


class UsernameGet():
    """
    Segédosztály, amely egy adott felhasználó azonosítója (user_id) alapján
    lekéri annak felhasználónevét.

    A lekérdezés csak aktív felhasználókra vonatkozik.
    Ha a felhasználó nem található vagy inaktív, UserNotFoundError kivételt dob.

    Metódusok:
        __new__(cls, user_id) -> str | None:
            Visszaadja a felhasználónevét stringként, vagy kivételt dob,
            ha a megadott user_id nem érvényes vagy a fiók inaktív.
    """
    def __new__(cls, ip: str, user_id: UUID) -> str | None:  # type: ignore[misc]
        if user_id:
            with SessionLocal() as Session:
                username = Session.query(
                    user_model.User.username).filter(
                    user_model.User.id == user_id,
                    user_model.User.is_active == True).first()
            if username is not None:
                return str(username[0][0])
            elif username is None:
                raise UserNotFoundError(
                    ip=ip, message="A megadott felhasználói fiók nem található vagy inaktív.", extra={"user_id": str(user_id)})
