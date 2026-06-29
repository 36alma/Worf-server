from uuid import UUID
from db.session import SessionLocal
from models import permission_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, MissingPrerequisites


class CheckPermissionExits():
    """
    Jogosultság létezésének ellenőrzése jogosultság azonosító vagy név alapján.

    Meghívás:
    - közvetlenül a class név hívásával (a logika a `__new__`-ben van)

    Példa:
    ```python
    exists = CheckPermissionExits(ip="127.0.0.1", permission_id=some_uuid)
    exists_by_name = CheckPermissionExits(ip="127.0.0.1", permission_name="groups.read")
    ```

    Visszatérési érték:
    - `True`: a jogosultság létezik
    - `False`: a jogosultság nem létezik

    Raise:
    - `MissingPrerequisites`: ha sem `permission_id`, sem `permission_name` nincs megadva
    - `DatabaseError`: adatbázis hiba esetén
    """
    def __new__(cls, ip: str | bool = False, permission_id: UUID | None = None, permission_name: str | None = None) -> bool | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    if isinstance(permission_name, str):
                        db_permission_byname = Session.query(
                            permission_model.Permission).filter(
                            permission_model.Permission.name == permission_name).first()
                        if db_permission_byname:
                            return True
                        else:
                            return False
                    elif isinstance(permission_id, UUID):
                        db_permission_byid = Session.query(
                            permission_model.Permission).filter(
                            permission_model.Permission.id == permission_id).first()
                        if db_permission_byid:
                            return True
                        else:
                            return False
                    else:
                        raise MissingPrerequisites(
                            ip=ip,
                            message="Jogosultság ellenőrzéshez `permission_id` vagy `permission_name` megadása kötelező.",
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"Váratlan adatbázishiba a jogosultság ellenőrzésekor "
                        f"(PERMISSION_ID:{permission_id}, PERMISSION_NAME:{permission_name}): {exc}"
                    ),
                )
