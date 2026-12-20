from uuid import UUID
from services.user.utils.get.user_role_id import GetUserRoleID
from db.session import SessionLocal
from core import DatabaseError, RecordNotFoundError
from sqlalchemy.exc import SQLAlchemyError
from models import role_model


class GetUserRoleName():
    """
    Lekéri egy felhasználó szerepkörének nevét a felhasználó azonosítója alapján.

    Meghívás:
    ```python
    from services.user.utils.get.user_role_name import GetUserRoleName

    role_name = GetUserRoleName(ip="127.0.0.1", user_id=user_id)
    ```

    Visszatérési érték:
    - `str`: a szerepkör neve, ha a felhasználóhoz tartozó role rekord megtalálható.

    Kivétel (`raise`):
    - `RecordNotFoundError`: ha a szerepkör azonosítóhoz nem található szerepkör név.
    - `DatabaseError`: ha lekérdezés közben adatbázis hiba történik.
    """
    def __new__(cls, ip: str, user_id: UUID):  # type: ignore[misc]
        user_role_id = GetUserRoleID(ip=ip, user_id=user_id)
        if user_role_id:
            with SessionLocal() as Session:
                try:
                    with Session.begin():
                        db_role = Session.query(role_model.Role).filter(
                            role_model.Role.id == user_role_id).first()
                        if db_role:
                            return db_role.name
                        else:
                            raise RecordNotFoundError(
                                ip=ip,
                                message="A felhasználó szerepkörének neve nem található.",
                                extra={"user_role_id": str(user_role_id)},
                            )
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message=(
                            "Váratlan adatbázishiba a "
                            "felhasználó szerepkör-nevének lekérdezése során"
                        ),
                        extra={"error_type": type(exc).__name__, "user_role_id": str(user_role_id), "error_message": str(exc)},
                    )
