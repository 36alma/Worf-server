from models import user_model
from db.session import SessionLocal
from core import RecordNotFoundError


class GetUserRoleID():
    """
    A felhasználó azonosítójához tartozó szerepkör (role_id) kinyerése.

    Használat:
        >>> role_id = GetUserRoleID(ip="127.0.0.1", user_id="b7e1...")
        >>> print(role_id)  # str

    Visszatérési érték:
        - `str`: a felhasználóhoz tartozó `role_id`.

    Raises:
        RecordNotFoundError: ha a felhasználó nem létezik vagy inaktív.
    """

    def __new__(cls, ip: str, user_id: str,) -> str:
        with SessionLocal() as Session:
            db_user_role_id = Session.query(user_model.User.role_id).filter(user_model.User.id == user_id,user_model.User.is_active == True).first()
            if db_user_role_id:
                return db_user_role_id[0]
            else:
                raise RecordNotFoundError(ip=ip,message=f"(USER_ID:{user_id}) A megadott felhasználó nem található vagy inaktív.")
