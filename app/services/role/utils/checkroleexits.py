from uuid import UUID
from db.session import SessionLocal
from models import role_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, MissingPrerequisites


class CheckRoleExits():
    """
    Szerepkör létezésének ellenőrzése szerepkör azonosító vagy név alapján.

    Meghívás:
    - közvetlenül a class név hívásával (a logika a `__new__`-ben van)

    Példa:
    ```python
    exists = CheckRoleExits(ip="127.0.0.1", role_id=some_uuid)
    exists_by_name = CheckRoleExits(ip="127.0.0.1", role_name="admin")
    ```

    Visszatérési érték:
    - `True`: a szerepkör létezik
    - `False`: a szerepkör nem létezik

    Raise:
    - `MissingPrerequisites`: ha sem `role_id`, sem `role_name` nincs megadva
    - `DatabaseError`: adatbázis hiba esetén
    """

    # type: ignore[misc]
    def __new__(cls, ip: str | bool = False, role_id: UUID |
                None = None, role_name: str | None = None) -> bool:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    if isinstance(role_name, str):
                        db_role_byname = Session.query(
                            role_model.Role).filter(
                            role_model.Role.name == role_name).first()
                        if db_role_byname:
                            return True
                        else:
                            return False
                    elif isinstance(role_id, UUID):
                        db_role_byid = Session.query(
                            role_model.Role).filter(
                            role_model.Role.id == role_id).first()
                        if db_role_byid:
                            return True
                        else:
                            return False
                    else:
                        raise MissingPrerequisites(
                            ip=ip,
                            extra={},
                            message="Szerepkör ellenőrzéshez `role_id` vagy `role_name` megadása kötelező.",
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    extra={"error_type": type(exc).__name__, "role_id": str(role_id), "role_name": str(role_name), "error_message": str(exc)},
                    message="Váratlan adatbázishiba a szerepkör ellenőrzésekor.",
                )
